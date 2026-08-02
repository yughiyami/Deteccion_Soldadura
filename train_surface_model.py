#!/usr/bin/env python
"""Retrain the SURFACE defect model (task 5.2).

Per-model dataset assignment (design "Retraining Slice"): this script only ever
trains on surface corpora — GC10-DET for the served taxonomy, NEU-DET as a
pretraining stage. It never touches the weld datasets, and there is no code path
that maps one dataset's labels onto another's; see `training/dataset_config.py`.

    python train_surface_model.py --dry-run              # validate + print plan
    python train_surface_model.py                        # NEU-DET -> GC10-DET
    python train_surface_model.py --stages finetune      # legacy: GC10-DET only
    python train_surface_model.py --dataset-config my.yaml

A completed run overwrites `models/surface_model.pt` (the path
`api/services/model_catalog.py` serves and `scripts/export_onnx.py` exports);
re-export and re-run the parity suite afterwards — the script prints both
commands. Training runs OUTSIDE CI (spec: "CI does not run training").
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from api.services.model_catalog import SURFACE  # noqa: E402
from training import runner  # noqa: E402
from training.dataset_config import ConfigError, default_config_path  # noqa: E402

MODEL = SURFACE

#: Kept as module-level names because the pre-Slice-5 script exposed them.
CLASS_NAMES = {}


def prepare_stage_data(config, stage):
    """Download + normalise one stage's dataset. Patch point for tests."""
    return runner.prepare(config, stage)


def train_stage(config, stage, data_yaml, weights, device=None):
    """Run one stage. Patch point for tests."""
    return runner.train(config, stage, data_yaml, weights, device=device)


def main(argv: list[str] | None = None) -> int:
    args = runner.build_parser(MODEL, __doc__).parse_args(argv)

    try:
        config = runner.resolve_config(MODEL, args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    global CLASS_NAMES
    CLASS_NAMES = dict(enumerate(config.serving_taxonomy))

    stages = runner.select_stages(config, args)
    code = runner.report_plan(config, stages, args.require_pinned)
    if code:
        return code
    if args.dry_run:
        print("\n[dry-run] nothing downloaded, nothing trained.")
        return 0

    weights = config.base_weights
    best = None
    for stage in stages:
        data_yaml = prepare_stage_data(config, stage)
        best = train_stage(config, stage, data_yaml, weights, device=args.device)
        # The pretrain stage hands its BACKBONE to the next stage; its detection
        # head is rebuilt for the new taxonomy by Ultralytics, which is exactly
        # why NEU-DET's six labels can never appear in a served response.
        weights = str(best)

    if best and not args.no_publish and stages[-1].role == "finetune":
        runner.publish(config, best)
    return 0


def prepare_dataset() -> int:
    """Pre-Slice-5 entry point: GC10-DET only, published to `models/`."""
    return main(["--stages", "finetune"])


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
