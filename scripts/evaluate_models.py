#!/usr/bin/env python
"""Per-class precision and recall of a served YOLO model on a labelled split.

Runs the ONNX (or `.pt`) model IN-PROCESS through the same inference service the
API uses, so the numbers describe exactly what the API serves: same letterbox,
same confidence threshold (0.25), same NMS. No HTTP involved.

    python scripts/evaluate_models.py --model weld    --split D:/data/welding-2/test
    python scripts/evaluate_models.py --model surface --split D:/data/gc10_yolo_dataset/images/val
    python scripts/evaluate_models.py --model weld --split ... --json-out weld.json

What is computed
----------------
For every class, at IoU >= 0.5 (configurable): true positives, false positives and
misses, precision = TP / (TP + FP) and recall = TP / (TP + FN), each with a 95 %
Wilson score interval. A detection matches a ground-truth box only when the class
name is the same and the IoU reaches the threshold; each ground-truth box is
claimed at most once, by the most confident detection (the usual greedy rule). A
wrong-class detection counts twice: a false positive of the predicted class and a
miss of the true class.

Both label formats are accepted in the same file: a line of 5 values is a box
(`class cx cy w h`), a line of more than 5 values is a polygon
(`class x1 y1 x2 y2 ...`) whose ground-truth box is the bounding box of its
points. Roboflow segmentation exports are polygons.

Class names come from the dataset's `data.yaml`, never from class-id equality:
a dataset and a model may order their classes differently.

What this is NOT
----------------
It is not a probability of detection (POD). It is measured on a dataset split, not
on independent physical flaws, and it says nothing about what the model does on
photos that look unlike the dataset. See docs/model_card.md.

The pure functions (label parsing, IoU, matching, Wilson, summary) have no heavy
dependencies and are unit-tested in tests/unit/test_evaluate_models.py. OpenCV and
the inference service are imported only when a split is actually evaluated.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

Box = Tuple[float, float, float, float]

IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".bmp")
DEFAULT_IOU = 0.5
WILSON_Z = 1.96  # 95 %
#: Classes that localise the weld bead; excluded from the "defect classes" summary.
DEFAULT_LOCALISATION = ("Good Welding", "Good Weld")


# --- data ------------------------------------------------------------------------------


@dataclass(frozen=True)
class GroundTruth:
    class_name: str
    bbox: Box


@dataclass(frozen=True)
class Detected:
    class_name: str
    confidence: float
    bbox: Box


@dataclass
class ClassCounts:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    matched_confidences: List[float] = field(default_factory=list)

    def add(self, other: "ClassCounts") -> None:
        self.tp += other.tp
        self.fp += other.fp
        self.fn += other.fn
        self.matched_confidences.extend(other.matched_confidences)


# --- labels ----------------------------------------------------------------------------


def parse_label_line(line: str) -> Tuple[int, Box]:
    """One YOLO label line -> ``(class_id, (x1, y1, x2, y2))`` in 0-1 coordinates.

    5 values: a box ``cx cy w h``. More than 5: a polygon of ``(x, y)`` pairs,
    reduced to its bounding box. Anything else is rejected, never guessed.
    """
    parts = line.split()
    if len(parts) < 5:
        raise ValueError(f"label needs a class and at least 4 values: {line!r}")
    try:
        class_value = float(parts[0])
        values = [float(token) for token in parts[1:]]
    except ValueError as exc:
        raise ValueError(f"non-numeric label line: {line!r}") from exc
    if class_value != int(class_value) or class_value < 0:
        raise ValueError(f"class id must be a non-negative integer: {line!r}")
    class_id = int(class_value)

    if len(values) == 4:
        cx, cy, width, height = values
        if width <= 0 or height <= 0:
            raise ValueError(f"box with no area: {line!r}")
        return class_id, (cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2)

    if len(values) % 2 != 0 or len(values) < 6:
        raise ValueError(f"polygon needs an even number of coordinates (>= 3 points): {line!r}")
    xs, ys = values[0::2], values[1::2]
    return class_id, (min(xs), min(ys), max(xs), max(ys))


def read_ground_truth(
    path: Path, names: Sequence[str], width: int, height: int
) -> List[GroundTruth]:
    """Ground-truth boxes of one image, in pixels, clipped to the image."""
    path = Path(path)
    if not path.exists():
        return []
    boxes: List[GroundTruth] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            class_id, (x1, y1, x2, y2) = parse_label_line(line)
        except ValueError as exc:
            raise ValueError(f"{path.name}:{number}: {exc}") from exc
        if class_id >= len(names):
            raise ValueError(f"{path.name}:{number}: class id {class_id} is not in the class names")
        boxes.append(
            GroundTruth(
                class_name=names[class_id],
                bbox=(
                    min(max(x1 * width, 0.0), width),
                    min(max(y1 * height, 0.0), height),
                    min(max(x2 * width, 0.0), width),
                    min(max(y2 * height, 0.0), height),
                ),
            )
        )
    return boxes


def label_kind(line: str) -> str:
    """``"box"`` or ``"polygon"`` (for the dataset description)."""
    return "box" if len(line.split()) == 5 else "polygon"


# --- geometry and matching -----------------------------------------------------------------


def iou(a: Box, b: Box) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _key(name: str) -> str:
    return name.strip().casefold()


def match_image(
    ground_truth: Sequence[GroundTruth],
    detections: Sequence[Detected],
    iou_threshold: float = DEFAULT_IOU,
) -> Dict[str, ClassCounts]:
    """Per-class TP/FP/FN of one image (greedy, most confident detection first)."""
    display: Dict[str, str] = {}
    for item in list(ground_truth) + list(detections):
        display.setdefault(_key(item.class_name), item.class_name.strip())

    result: Dict[str, ClassCounts] = {}

    def counts(name: str) -> ClassCounts:
        return result.setdefault(display[_key(name)], ClassCounts())

    claimed = [False] * len(ground_truth)
    for detection in sorted(detections, key=lambda d: d.confidence, reverse=True):
        best, best_iou = None, 0.0
        for index, truth in enumerate(ground_truth):
            if claimed[index] or _key(truth.class_name) != _key(detection.class_name):
                continue
            overlap = iou(truth.bbox, detection.bbox)
            if overlap > best_iou:
                best, best_iou = index, overlap
        row = counts(detection.class_name)
        if best is not None and best_iou >= iou_threshold:
            claimed[best] = True
            row.tp += 1
            row.matched_confidences.append(detection.confidence)
        else:
            row.fp += 1
    for index, truth in enumerate(ground_truth):
        if not claimed[index]:
            counts(truth.class_name).fn += 1
    return result


# --- statistics ----------------------------------------------------------------------------


def wilson_interval(successes: int, trials: int, z: float = WILSON_Z) -> Optional[Tuple[float, float]]:
    """Wilson score interval of a proportion; ``None`` when there are no trials."""
    if successes < 0 or trials < 0 or successes > trials:
        raise ValueError(f"impossible counts: {successes} of {trials}")
    if trials == 0:
        return None
    p = successes / trials
    z2 = z * z
    denominator = 1 + z2 / trials
    centre = (p + z2 / (2 * trials)) / denominator
    half = z * math.sqrt(p * (1 - p) / trials + z2 / (4 * trials * trials)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def _ratio(successes: int, trials: int) -> Optional[float]:
    return successes / trials if trials else None


def _scores(tp: int, fp: int, fn: int) -> Dict[str, Any]:
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "support": tp + fn,
        "predicted": tp + fp,
        "precision": _ratio(tp, tp + fp),
        "recall": _ratio(tp, tp + fn),
        "precision_ci": wilson_interval(tp, tp + fp),
        "recall_ci": wilson_interval(tp, tp + fn),
    }


def _mean(values: Iterable[Optional[float]]) -> Optional[float]:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def _micro(stats: Dict[str, ClassCounts], skip: Sequence[str] = ()) -> Dict[str, Any]:
    skipped = {_key(name) for name in skip}
    kept = [c for name, c in stats.items() if _key(name) not in skipped]
    return _scores(sum(c.tp for c in kept), sum(c.fp for c in kept), sum(c.fn for c in kept))


def summarize(
    stats: Dict[str, ClassCounts], localisation_classes: Sequence[str] = DEFAULT_LOCALISATION
) -> Dict[str, Any]:
    rows = [{"class": name, **_scores(c.tp, c.fp, c.fn)} for name, c in sorted(stats.items())]
    return {
        "classes": rows,
        "micro": _micro(stats),
        "micro_defects": _micro(stats, localisation_classes),
        "macro": {
            "precision": _mean(r["precision"] for r in rows),
            "recall": _mean(r["recall"] for r in rows),
        },
    }


# --- formatting ------------------------------------------------------------------------------------


def _cell(value: Optional[float], interval: Optional[Tuple[float, float]]) -> str:
    if value is None:
        return "n/d"
    return f"{value:.3f} [{interval[0]:.3f}, {interval[1]:.3f}]"


def _table_row(label: str, row: Dict[str, Any]) -> str:
    return (
        f"| {label} | {row['support']} | {row['tp']} | {row['fp']} | {row['fn']} | "
        f"{_cell(row['precision'], row['precision_ci'])} | {_cell(row['recall'], row['recall_ci'])} |"
    )


def format_markdown(summary: Dict[str, Any], *, title: str, iou_threshold: float = DEFAULT_IOU) -> str:
    lines = [
        f"### {title}",
        "",
        f"IoU >= {iou_threshold}; intervals are 95 % Wilson score intervals; n/d = no trials.",
        "",
        "| Class | Support | TP | FP | FN | Precision [95 % CI] | Recall [95 % CI] |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += [_table_row(row["class"], row) for row in summary["classes"]]
    lines.append(_table_row("**all classes (micro)**", summary["micro"]))
    lines.append(_table_row("**defect classes only (micro)**", summary["micro_defects"]))
    macro = summary["macro"]
    lines += [
        "",
        "Macro average over classes with a defined value: "
        f"precision {_fmt(macro['precision'])}, recall {_fmt(macro['recall'])}.",
    ]
    return "\n".join(lines) + "\n"


def _fmt(value: Optional[float]) -> str:
    return "n/d" if value is None else f"{value:.3f}"


# --- dataset layout --------------------------------------------------------------------------------------


def resolve_split(path: Path) -> Tuple[Path, Path]:
    """``(images_dir, labels_dir)`` of a split.

    Accepts a split directory that holds ``images/`` and ``labels/`` (Roboflow
    layout), or an images directory whose labels sit in the sibling ``labels``
    tree (Ultralytics layout: ``images/val`` -> ``labels/val``).
    """
    path = Path(path)
    if (path / "images").is_dir() and (path / "labels").is_dir():
        return path / "images", path / "labels"
    parts = list(path.parts)
    if "images" in parts:
        index = len(parts) - 1 - parts[::-1].index("images")
        labels = Path(*parts[:index], "labels", *parts[index + 1 :])
        if labels.is_dir():
            return path, labels
    raise FileNotFoundError(f"no labels directory found for {path}")


def find_data_yaml(split: Path) -> Path:
    split = Path(split)
    for candidate in (split, split.parent, split.parent.parent):
        found = candidate / "data.yaml"
        if found.is_file():
            return found
    raise FileNotFoundError(f"no data.yaml next to {split} or in its two parent directories")


def read_class_names(data_yaml: Path) -> List[str]:
    import yaml

    names = (yaml.safe_load(Path(data_yaml).read_text(encoding="utf-8")) or {}).get("names")
    if isinstance(names, dict):
        if sorted(int(key) for key in names) != list(range(len(names))):
            raise ValueError(f"class ids in {data_yaml} are not 0..n-1")
        return [str(names[key]) for key in sorted(names, key=int)]
    if isinstance(names, list):
        return [str(name) for name in names]
    raise ValueError(f"no class names in {data_yaml}")


# --- running a model ---------------------------------------------------------------------------------------


def evaluate(
    model: str,
    split: Path,
    *,
    data_yaml: Optional[Path] = None,
    iou_threshold: float = DEFAULT_IOU,
    limit: Optional[int] = None,
    localisation_classes: Sequence[str] = DEFAULT_LOCALISATION,
) -> Dict[str, Any]:
    """Run ``model`` over every image of ``split`` and return the full report."""
    import cv2

    from api.services import provenance
    from api.services.inference_service import build_inference_service, resolve_backend
    from api.services.onnx_service import load_model

    images_dir, labels_dir = resolve_split(split)
    names = read_class_names(data_yaml or find_data_yaml(Path(split)))
    images = sorted(p for p in images_dir.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    if limit:
        images = images[:limit]
    if not images:
        raise FileNotFoundError(f"no images in {images_dir}")

    service = build_inference_service()
    backend = resolve_backend(service, model)

    totals: Dict[str, ClassCounts] = {}
    polygons = boxes = 0
    for path in images:
        frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError(f"unreadable image: {path}")
        height, width = frame.shape[:2]
        label_path = labels_dir / f"{path.stem}.txt"
        truth = read_ground_truth(label_path, names, width, height)
        if label_path.exists():
            for line in label_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    kind = label_kind(line)
                    polygons += kind == "polygon"
                    boxes += kind == "box"
        found = [
            Detected(d.class_name, d.confidence, tuple(d.bbox))
            for d in service.predict(model, frame)
        ]
        for name, counts in match_image(truth, found, iou_threshold).items():
            totals.setdefault(name, ClassCounts()).add(counts)

    model_names: List[str] = []
    if backend == "onnx":
        model_names = [load_model(model).names[i] for i in sorted(load_model(model).names)]
    path_of_model = provenance.model_file(model, backend)
    return {
        "model": model,
        "backend": backend,
        "model_file": path_of_model.name if path_of_model else None,
        "model_sha256": provenance.file_sha256(path_of_model) if path_of_model else None,
        "confidence_threshold": getattr(service, "conf_threshold_for", lambda m: None)(model),
        "iou_nms_threshold": getattr(service, "iou_threshold_for", lambda m: None)(model),
        "match_iou": iou_threshold,
        "split": str(split),
        "images": len(images),
        "ground_truth_boxes": boxes,
        "ground_truth_polygons": polygons,
        "dataset_classes": names,
        "model_classes": model_names,
        "summary": summarize(totals, localisation_classes),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", required=True, choices=("weld", "surface"))
    parser.add_argument("--split", required=True, type=Path, help="split directory or images directory")
    parser.add_argument("--data-yaml", type=Path, default=None)
    parser.add_argument("--iou", type=float, default=DEFAULT_IOU, help="match IoU (default 0.5)")
    parser.add_argument("--limit", type=int, default=None, help="evaluate only the first N images")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    report = evaluate(
        args.model, args.split, data_yaml=args.data_yaml, iou_threshold=args.iou, limit=args.limit
    )
    print(
        f"model={report['model_file']} backend={report['backend']} sha256={report['model_sha256']}\n"
        f"conf={report['confidence_threshold']} nms_iou={report['iou_nms_threshold']} "
        f"images={report['images']} gt_boxes={report['ground_truth_boxes']} "
        f"gt_polygons={report['ground_truth_polygons']}\n"
        f"dataset classes: {report['dataset_classes']}\nmodel classes:   {report['model_classes']}\n"
    )
    print(format_markdown(report["summary"], title=f"{args.model} on {args.split}", iou_threshold=args.iou))
    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2, default=list), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
