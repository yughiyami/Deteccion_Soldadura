"""Per-model dataset assignment for retraining (tasks 5.1-5.3).

Design, "Retraining Slice":

    Class-mapping strategy: datasets have divergent taxonomies (NEU-DET,
    GC10-DET, Kaggle Welding Defect), so use **per-model dataset assignment**
    (surface model = GC10-DET/NEU-DET surface classes; weld model = Kaggle
    Welding Defect) rather than a forced merge that would collapse incompatible
    labels.

This module turns that sentence into a schema with teeth. Two rules do the work:

1. There is NO field for remapping one dataset's labels onto another's. A
   forced merge is not rejected at review time, it is *unexpressible* — and a
   config that tries anyway (``class_map``, ``merge_into``, ...) is refused with
   a message that names the ADR.
2. The single ``finetune`` stage's dataset MUST declare exactly the
   ``serving_taxonomy``, i.e. the class list the deployed model emits. Any
   dataset with a different taxonomy can only appear as a ``pretrain`` stage,
   whose detection head is discarded before fine-tuning; its labels never reach
   production output.

Weight paths come from :mod:`api.services.model_catalog`, the same source
``scripts/export_onnx.py`` and the API runtime read, so a retrained model lands
exactly where the exporter looks for it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

import yaml

from api.services import model_catalog

ROLE_PRETRAIN = "pretrain"
ROLE_FINETUNE = "finetune"
ROLES = (ROLE_PRETRAIN, ROLE_FINETUNE)

#: Annotation layouts the prepare step knows how to hand to Ultralytics.
FORMAT_VOC_XML = "voc-xml"
FORMAT_YOLO = "yolo"
FORMATS = (FORMAT_VOC_XML, FORMAT_YOLO)

#: Keys whose only purpose would be to fold one taxonomy into another.
FORBIDDEN_DATASET_KEYS = ("class_map", "class_mapping", "merge_into", "remap", "aliases")

CONFIG_DIR = Path(__file__).resolve().parent / "configs"


class ConfigError(ValueError):
    """A training config is malformed, or asks for something the ADR forbids."""


@dataclass(frozen=True)
class DatasetSpec:
    """One corpus, its taxonomy, and where it is fetched from."""

    key: str
    name: str
    #: ``kaggle:owner/slug`` | ``roboflow:workspace/project/version`` | ``local:path``
    source: str
    format: str
    classes: tuple[str, ...]
    #: Exact version/commit/hash of the copy actually trained on. ``None`` until
    #: a real download happens; recorded in ``docs/metrics.md`` at that point.
    version: str | None = None
    #: How train/val was split (e.g. ``"random 80/20, seed=42"``).
    split: str | None = None
    notes: str = ""

    @property
    def is_pinned(self) -> bool:
        return bool(self.version)


@dataclass(frozen=True)
class Stage:
    """One training pass. ``pretrain`` warms the backbone; ``finetune`` ships."""

    role: str
    dataset: str
    epochs: int
    enabled: bool = True
    #: Freeze the first N layers (Ultralytics ``freeze``); ``None`` = train all.
    freeze: int | None = None


@dataclass(frozen=True)
class TrainingConfig:
    model: str
    base_weights: str
    run_name: str
    serving_taxonomy: tuple[str, ...]
    datasets: Mapping[str, DatasetSpec]
    stages: tuple[Stage, ...]
    imgsz: int = model_catalog.IMAGE_SIZE
    batch: int = 16
    patience: int = 10
    project: str = "runs/detect"
    data_root: str = "datasets"
    source_path: Path | None = None

    # -- lookups ------------------------------------------------------------

    def dataset(self, key: str) -> DatasetSpec:
        try:
            return self.datasets[key]
        except KeyError:
            raise ConfigError(f"unknown dataset {key!r}") from None

    def finetune_stage(self) -> Stage:
        return next(stage for stage in self.stages if stage.role == ROLE_FINETUNE)

    def active_stages(self, roles: Iterable[str] | None = None) -> tuple[Stage, ...]:
        wanted = tuple(roles) if roles is not None else ROLES
        return tuple(s for s in self.stages if s.enabled and s.role in wanted)

    def weights_target(self) -> Path:
        """Where the finetuned ``best.pt`` must be copied for the API to serve it."""
        return model_catalog.torch_path(self.model)

    @property
    def unpinned_datasets(self) -> tuple[DatasetSpec, ...]:
        used = {stage.dataset for stage in self.stages}
        return tuple(self.datasets[k] for k in sorted(used) if not self.datasets[k].is_pinned)

    # -- reporting ----------------------------------------------------------

    def describe(self, stages: Iterable[Stage] | None = None) -> str:
        selected = tuple(stages) if stages is not None else self.active_stages()
        lines = [
            f"model            : {self.model}",
            f"config           : {self.source_path or '<inline>'}",
            f"base weights     : {self.base_weights}",
            f"image size       : {self.imgsz}  batch: {self.batch}  patience: {self.patience}",
            f"serving taxonomy : {len(self.serving_taxonomy)} classes "
            f"[{', '.join(self.serving_taxonomy)}]",
            f"weights target   : {self.weights_target()}",
            f"onnx target      : {model_catalog.onnx_path(self.model)}",
            "stages:",
        ]
        for index, stage in enumerate(selected, start=1):
            spec = self.dataset(stage.dataset)
            pin = spec.version or "UNPINNED (record it in docs/metrics.md before training)"
            lines += [
                f"  {index}. {stage.role:<8} dataset={stage.dataset} epochs={stage.epochs}"
                + (f" freeze={stage.freeze}" if stage.freeze else ""),
                f"     source  : {spec.source}   format={spec.format}",
                f"     version : {pin}",
                f"     classes : {len(spec.classes)} [{', '.join(spec.classes)}]",
            ]
            if spec.notes:
                lines.append(f"     note    : {spec.notes}")
        if not selected:
            lines.append("  (none selected)")
        return "\n".join(lines)


# --- loading -----------------------------------------------------------------


def default_config_path(model: str, variant: str | None = None) -> Path:
    """Shipped config for ``model``; ``variant`` selects an alternative corpus."""
    model_catalog.require_model(model)
    stem = model if variant is None else f"{model}-{variant}"
    return CONFIG_DIR / f"{stem}.yaml"


def load_config(path: str | Path) -> TrainingConfig:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"training config not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: expected a mapping at the top level")
    return _build(raw, path)


def _require(raw: Mapping[str, object], key: str, path: Path) -> object:
    if key not in raw:
        raise ConfigError(f"{path}: missing required key {key!r}")
    return raw[key]


def _strings(value: object, path: Path, where: str) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{path}: {where} must be a list of strings")
    return tuple(value)


def _build(raw: Mapping[str, object], path: Path) -> TrainingConfig:
    model = _require(raw, "model", path)
    if model not in model_catalog.MODELS:
        raise ConfigError(
            f"{path}: model {model!r} is not one of {', '.join(model_catalog.MODELS)}"
        )

    taxonomy = _strings(_require(raw, "serving_taxonomy", path), path, "serving_taxonomy")
    if not taxonomy:
        raise ConfigError(f"{path}: serving_taxonomy must not be empty")

    datasets = _build_datasets(_require(raw, "datasets", path), path)
    stages = _build_stages(_require(raw, "stages", path), datasets, path)

    finetune = [s for s in stages if s.role == ROLE_FINETUNE]
    if len(finetune) != 1:
        raise ConfigError(f"{path}: expected exactly one {ROLE_FINETUNE!r} stage, got {len(finetune)}")
    if stages[-1].role != ROLE_FINETUNE:
        raise ConfigError(f"{path}: the {ROLE_FINETUNE!r} stage must be last — it fixes the taxonomy")

    served_by = datasets[finetune[0].dataset]
    if served_by.classes != taxonomy:
        raise ConfigError(
            f"{path}: dataset {served_by.key!r} declares {list(served_by.classes)} but "
            f"serving_taxonomy is {list(taxonomy)}. The finetune dataset must carry the served "
            "labels EXACTLY; a dataset with a different taxonomy belongs in a 'pretrain' stage "
            "(design: per-model dataset assignment, no forced label merge)."
        )

    defaults = TrainingConfig.__dataclass_fields__
    optional: dict[str, object] = {}
    for key in ("imgsz", "batch", "patience"):
        optional[key] = int(raw.get(key, defaults[key].default))
    for key in ("project", "data_root"):
        optional[key] = str(raw.get(key, defaults[key].default))
    if optional["imgsz"] % 32:
        raise ConfigError(f"{path}: imgsz must be a multiple of 32 (YOLO stride)")

    return TrainingConfig(
        model=str(model),
        base_weights=str(_require(raw, "base_weights", path)),
        run_name=str(_require(raw, "run_name", path)),
        serving_taxonomy=taxonomy,
        datasets=datasets,
        stages=stages,
        source_path=path,
        **optional,  # type: ignore[arg-type]
    )


def _build_datasets(raw: object, path: Path) -> dict[str, DatasetSpec]:
    if not isinstance(raw, dict) or not raw:
        raise ConfigError(f"{path}: 'datasets' must be a non-empty mapping")
    specs: dict[str, DatasetSpec] = {}
    for key, body in raw.items():
        if not isinstance(body, dict):
            raise ConfigError(f"{path}: dataset {key!r} must be a mapping")
        forbidden = sorted(set(body) & set(FORBIDDEN_DATASET_KEYS))
        if forbidden:
            raise ConfigError(
                f"{path}: dataset {key!r} declares {forbidden} — cross-dataset class "
                "remapping is not supported ON PURPOSE. The design forbids a forced merge "
                "that would collapse incompatible labels; assign the dataset to a model, or "
                "use it as a 'pretrain' stage whose labels are discarded."
            )
        fmt = str(body.get("format", FORMAT_YOLO))
        if fmt not in FORMATS:
            raise ConfigError(f"{path}: dataset {key!r} format {fmt!r} not in {FORMATS}")
        classes = _strings(body.get("classes", []), path, f"dataset {key!r} classes")
        if not classes:
            raise ConfigError(f"{path}: dataset {key!r} must list its classes")
        specs[str(key)] = DatasetSpec(
            key=str(key),
            name=str(body.get("name", key)),
            source=str(_require(body, "source", path)),
            format=fmt,
            classes=classes,
            version=(str(body["version"]) if body.get("version") else None),
            split=(str(body["split"]) if body.get("split") else None),
            notes=str(body.get("notes", "")),
        )
    return specs


def _build_stages(raw: object, datasets: Mapping[str, DatasetSpec], path: Path) -> tuple[Stage, ...]:
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"{path}: 'stages' must be a non-empty list")
    stages: list[Stage] = []
    for body in raw:
        if not isinstance(body, dict):
            raise ConfigError(f"{path}: every stage must be a mapping")
        role = str(_require(body, "role", path))
        if role not in ROLES:
            raise ConfigError(f"{path}: stage role {role!r} not in {ROLES}")
        key = str(_require(body, "dataset", path))
        if key not in datasets:
            raise ConfigError(f"{path}: stage {role!r} refers to unknown dataset {key!r}")
        try:
            epochs = int(_require(body, "epochs", path))
        except (TypeError, ValueError):
            raise ConfigError(f"{path}: stage {role!r} epochs must be an integer") from None
        if epochs <= 0:
            raise ConfigError(f"{path}: stage {role!r} epochs must be > 0")
        freeze = body.get("freeze")
        stages.append(
            Stage(
                role=role,
                dataset=key,
                epochs=epochs,
                enabled=bool(body.get("enabled", True)),
                freeze=int(freeze) if freeze is not None else None,
            )
        )
    return tuple(stages)


__all__ = [
    "CONFIG_DIR",
    "FORMATS",
    "FORMAT_VOC_XML",
    "FORMAT_YOLO",
    "ROLES",
    "ROLE_FINETUNE",
    "ROLE_PRETRAIN",
    "ConfigError",
    "DatasetSpec",
    "Stage",
    "TrainingConfig",
    "default_config_path",
    "load_config",
]
