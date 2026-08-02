#!/usr/bin/env python
"""Export the surface and weld YOLO weights to ONNX.

Task 3b.1. Design: "ONNX" — ``YOLO(pt).export(format='onnx', opset=12,
dynamic=False, imgsz=640)``.

Re-runnable on purpose: Slice 5 retrains both models (task 5.4) and re-exports
by running this script again against the new ``.pt`` files, then re-runs the
parity suite (task 5.7). Every flag lives in :mod:`api.services.model_catalog`,
so the runtime cannot disagree with what was exported.

    python scripts/export_onnx.py                 # both models, skip up-to-date
    python scripts/export_onnx.py --model weld    # one model
    python scripts/export_onnx.py --force         # re-export regardless

Requires ``ultralytics`` (and therefore ``torch``); the API container does not.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.services.model_catalog import (  # noqa: E402
    IMAGE_SIZE,
    MODELS,
    ONNX_DYNAMIC,
    ONNX_OPSET,
    onnx_path,
    torch_path,
)


def export_model(model: str, force: bool = False) -> Path:
    """Export one model; return the resulting ``.onnx`` path."""
    source = torch_path(model)
    target = onnx_path(model)
    if not source.exists():
        raise FileNotFoundError(f"missing weights for {model}: {source}")

    if target.exists() and not force:
        if target.stat().st_mtime >= source.stat().st_mtime:
            print(f"[skip] {model}: {target.name} is newer than {source.name}")
            return target

    from ultralytics import YOLO  # imported lazily: heavy, and only needed here

    print(f"[export] {model}: {source} -> {target}")
    produced = Path(
        YOLO(str(source)).export(
            format="onnx",
            opset=ONNX_OPSET,
            dynamic=ONNX_DYNAMIC,
            imgsz=IMAGE_SIZE,
        )
    )
    # Ultralytics writes beside the .pt with the same stem, which is already our
    # target — but it is not contractually guaranteed, so normalise.
    if produced.resolve() != target.resolve():
        shutil.move(str(produced), str(target))
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS, action="append", dest="models")
    parser.add_argument("--force", action="store_true", help="re-export even if up to date")
    args = parser.parse_args(argv)

    for model in args.models or list(MODELS):
        path = export_model(model, force=args.force)
        print(f"[ok] {model}: {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
