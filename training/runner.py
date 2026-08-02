"""Shared CLI, dataset preparation and stage execution for both training scripts.

`train_surface_model.py` and `train_model.py` keep their own entry points (and
their own defaults) but share everything below, so a fix to the VOC converter or
to the publish step lands on both models at once.

Every heavy import (`ultralytics`, `kagglehub`, `roboflow`, `cv2`, `sklearn`) is
LAZY. Planning a run — `--dry-run`, and the unit tests — must work on a host
that has none of them installed, which is the whole point of being able to check
a config before booking a GPU.
"""

from __future__ import annotations

import argparse
import dataclasses
import os
import shutil
import sys
import xml.etree.ElementTree as ET
from glob import glob
from pathlib import Path

import yaml

from api.services import model_catalog

from .dataset_config import (
    FORMAT_VOC_XML,
    ROLES,
    ConfigError,
    DatasetSpec,
    Stage,
    TrainingConfig,
    default_config_path,
    load_config,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


# --- CLI ---------------------------------------------------------------------


def build_parser(model: str, description: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=description, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--dataset-config",
        type=Path,
        default=None,
        help=f"training config YAML (default: {default_config_path(model).relative_to(REPO_ROOT)})",
    )
    parser.add_argument(
        "--stages",
        nargs="+",
        choices=ROLES,
        default=None,
        help="stage roles to run (default: every enabled stage). "
        "'--stages finetune' reproduces the pre-Slice-5 single-dataset run.",
    )
    parser.add_argument("--epochs", type=int, default=None, help="override epochs for every stage")
    parser.add_argument("--batch", type=int, default=None, help="override batch size")
    parser.add_argument("--device", default=None, help="Ultralytics device, e.g. 0 or cpu")
    parser.add_argument(
        "--data-root", type=Path, default=None, help="where prepared datasets are written"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate the config, print the plan, download and train nothing",
    )
    parser.add_argument(
        "--require-pinned",
        action="store_true",
        help="fail unless every dataset in the plan records an exact version (task 5.1)",
    )
    parser.add_argument(
        "--no-publish",
        action="store_true",
        help=f"leave the result in the run directory instead of overwriting "
        f"{model_catalog.torch_path(model).relative_to(REPO_ROOT)}",
    )
    return parser


def resolve_config(model: str, args: argparse.Namespace) -> TrainingConfig:
    """Load the requested config and refuse one that belongs to the other model."""
    path = args.dataset_config or default_config_path(model)
    config = load_config(path)
    if config.model != model:
        raise ConfigError(
            f"{path}: config declares model {config.model!r}, but this script trains {model!r}"
        )
    if args.batch:
        config = dataclasses.replace(config, batch=args.batch)
    if args.data_root:
        config = dataclasses.replace(config, data_root=str(args.data_root))
    return config


def select_stages(config: TrainingConfig, args: argparse.Namespace) -> tuple[Stage, ...]:
    stages = config.active_stages(roles=args.stages)
    if args.epochs:
        stages = tuple(dataclasses.replace(s, epochs=args.epochs) for s in stages)
    return stages


def report_plan(config: TrainingConfig, stages: tuple[Stage, ...], require_pinned: bool) -> int:
    """Print the plan; return a non-zero code when the plan must not proceed."""
    print(config.describe(stages))
    if not stages:
        print("\nerror: no stage selected", file=sys.stderr)
        return 1

    unpinned = [config.dataset(s.dataset) for s in stages if not config.dataset(s.dataset).is_pinned]
    if unpinned:
        names = ", ".join(spec.key for spec in unpinned)
        print(
            f"\nwarning: UNPINNED dataset versions: {names}. Task 5.1 requires the exact "
            "version/commit/split hash of what you actually downloaded to be recorded in "
            "docs/metrics.md (and mirrored back into this config) for the before/after "
            "comparison to be reproducible."
        )
        if require_pinned:
            print("error: --require-pinned given; refusing an unreproducible run.", file=sys.stderr)
            return 1
    return 0


# --- dataset preparation -----------------------------------------------------


def download(spec: DatasetSpec) -> Path:
    """Fetch ``spec`` and return the directory it landed in."""
    scheme, _, rest = spec.source.partition(":")
    if scheme == "local":
        path = Path(rest)
        if not path.is_absolute():
            path = REPO_ROOT / path
        if not path.exists():
            raise FileNotFoundError(f"{spec.key}: local dataset not found at {path}")
        return path
    if scheme == "kaggle":
        import kagglehub  # noqa: PLC0415 - heavy, only needed for a real run

        print(f"[download] {spec.key}: kaggle {rest}")
        return Path(kagglehub.dataset_download(rest))
    if scheme == "roboflow":
        from roboflow import Roboflow  # noqa: PLC0415

        api_key = os.getenv("ROBOFLOW_API_KEY")
        if not api_key:
            raise RuntimeError(f"{spec.key}: ROBOFLOW_API_KEY is not set")
        workspace, project, version = rest.split("/")
        print(f"[download] {spec.key}: roboflow {rest}")
        dataset = (
            Roboflow(api_key=api_key)
            .workspace(workspace)
            .project(project)
            .version(int(version))
            .download("yolov8")
        )
        return Path(dataset.location)
    raise ConfigError(f"{spec.key}: unsupported source scheme {scheme!r}")


def class_index(spec: DatasetSpec) -> dict[str, int]:
    """Label text -> class id, tolerating the numeric folder names GC10-DET ships."""
    index: dict[str, int] = {}
    for position, name in enumerate(spec.classes):
        index[name.lower().replace(" ", "_")] = position
        index[str(position + 1)] = position
    return index


def convert_voc_to_yolo(spec: DatasetSpec, source: Path, dest: Path, test_size: float = 0.2) -> Path:
    """Convert Pascal-VOC XML annotations to a YOLO tree; return its ``data.yaml``.

    Lifted from the original ``train_surface_model.prepare_dataset`` so both the
    GC10-DET finetune and the NEU-DET pretrain stage go through one converter.
    """
    import cv2  # noqa: PLC0415
    from sklearn.model_selection import train_test_split  # noqa: PLC0415

    if dest.exists():
        shutil.rmtree(dest)
    images_dir, labels_dir = dest / "images", dest / "labels"
    for split in ("train", "val"):
        (images_dir / split).mkdir(parents=True, exist_ok=True)
        (labels_dir / split).mkdir(parents=True, exist_ok=True)

    xml_files = glob(str(source / "**" / "*.xml"), recursive=True)
    if not xml_files:
        raise FileNotFoundError(f"{spec.key}: no VOC XML annotations under {source}")
    print(f"[prepare] {spec.key}: {len(xml_files)} annotations -> {dest}")

    index = class_index(spec)
    train_files, val_files = train_test_split(xml_files, test_size=test_size, random_state=42)
    kept = 0
    for split, files in (("train", train_files), ("val", val_files)):
        for xml_file in files:
            try:
                root = ET.parse(xml_file).getroot()
            except ET.ParseError as exc:
                print(f"  ! {xml_file}: {exc}")
                continue
            basename = Path(xml_file).stem
            image_path = _find_image(Path(xml_file).parent, source, basename)
            if image_path is None:
                continue
            image = cv2.imread(str(image_path))
            if image is None:
                continue
            height, width = image.shape[:2]

            rows = []
            for obj in root.findall("object"):
                name = (obj.findtext("name") or "").lower().replace(" ", "_")
                class_id = index.get(name)
                if class_id is None:
                    class_id = next((v for k, v in index.items() if k and k in name), None)
                box = obj.find("bndbox")
                if class_id is None or box is None:
                    continue
                xmin, ymin = float(box.findtext("xmin")), float(box.findtext("ymin"))
                xmax, ymax = float(box.findtext("xmax")), float(box.findtext("ymax"))
                rows.append(
                    f"{class_id} {((xmin + xmax) / 2) / width} {((ymin + ymax) / 2) / height} "
                    f"{(xmax - xmin) / width} {(ymax - ymin) / height}"
                )
            if not rows:
                continue
            shutil.copy(image_path, images_dir / split / image_path.name)
            (labels_dir / split / f"{basename}.txt").write_text("\n".join(rows) + "\n")
            kept += 1

    print(f"[prepare] {spec.key}: {kept} labelled images")
    return write_data_yaml(spec, dest)


def _find_image(sibling_dir: Path, source: Path, basename: str) -> Path | None:
    for ext in (".jpg", ".jpeg", ".png", ".bmp"):
        candidate = sibling_dir / f"{basename}{ext}"
        if candidate.exists():
            return candidate
    for match in glob(str(source / "**" / f"{basename}.*"), recursive=True):
        if match.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")):
            return Path(match)
    return None


def write_data_yaml(spec: DatasetSpec, root: Path) -> Path:
    path = root / "data.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "path": str(root.resolve()),
                "train": "images/train",
                "val": "images/val",
                "names": dict(enumerate(spec.classes)),
            }
        ),
        encoding="utf-8",
    )
    return path


def find_data_yaml(spec: DatasetSpec, root: Path) -> Path:
    """Locate the ``data.yaml`` a YOLO-format dataset ships with."""
    candidates = sorted(glob(str(root / "**" / "data.yaml"), recursive=True), key=len)
    if not candidates:
        raise FileNotFoundError(f"{spec.key}: no data.yaml under {root}")
    return Path(candidates[0])


def prepare(config: TrainingConfig, stage: Stage) -> Path:
    """Download + normalise the stage's dataset; return its ``data.yaml``."""
    spec = config.dataset(stage.dataset)
    source = download(spec)
    if spec.format == FORMAT_VOC_XML:
        dest = Path(config.data_root)
        if not dest.is_absolute():
            dest = REPO_ROOT / dest
        return convert_voc_to_yolo(spec, source, dest / f"{spec.key}_yolo")
    return find_data_yaml(spec, source)


# --- training ----------------------------------------------------------------


def train(config: TrainingConfig, stage: Stage, data_yaml: Path, weights: str, device=None) -> Path:
    """Run one stage; return the ``best.pt`` it produced."""
    from ultralytics import YOLO  # noqa: PLC0415

    name = f"{config.run_name}_{stage.role}"
    print(f"\n=== {stage.role}: {stage.dataset} ({stage.epochs} epochs) from {weights} ===")
    model = YOLO(weights)
    results = model.train(
        data=str(data_yaml),
        epochs=stage.epochs,
        imgsz=config.imgsz,
        batch=config.batch,
        patience=config.patience,
        freeze=stage.freeze,
        device=device,
        plots=True,
        project=config.project,
        name=name,
        exist_ok=True,
    )
    best = Path(results.save_dir) / "weights" / "best.pt"
    print(f"[done] {stage.role}: {best}")
    return best


def publish(config: TrainingConfig, best: Path) -> Path:
    """Copy the finetuned weights to the path the API and the exporter read.

    Deliberately does NOT re-export ONNX: `scripts/export_onnx.py` owns that, and
    a stale export is caught by `tests/parity` (task 5.7).
    """
    target = config.weights_target()
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(best, target)
    print(f"[publish] {best} -> {target}")
    print(f"[next] python scripts/export_onnx.py --model {config.model} --force")
    print("[next] pytest tests/parity   # task 5.7")
    return target
