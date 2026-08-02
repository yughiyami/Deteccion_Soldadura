#!/usr/bin/env python
"""Retrain the WELD defect model (task 5.3).

Per-model dataset assignment (design "Retraining Slice"): the weld model is
trained on the Kaggle Welding Defect Object Detection corpus, which REPLACES the
Roboflow dataset this script used before Slice 5. The Roboflow run is still
reproducible via `training/configs/weld-roboflow-legacy.yaml`.

    python train_model.py --dry-run                      # validate + print plan
    python train_model.py                                # Kaggle, 3 classes
    python train_model.py --dataset-config training/configs/weld-roboflow-legacy.yaml

HEADS UP — the two corpora do NOT share a taxonomy (3 classes vs 7), and this
script will not bridge them: mapping one onto the other is the "forced merge
that would collapse incompatible labels" the design rejects. Retraining on
Kaggle therefore CHANGES what the weld endpoint reports; see docs/metrics.md,
"Class Taxonomy Handling", before running it.

A completed run overwrites `models/welding_model.pt`; re-export ONNX and re-run
the parity suite afterwards (the script prints both commands). Training runs
OUTSIDE CI (spec: "CI does not run training").
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from api.services.model_catalog import WELD  # noqa: E402
from training import runner  # noqa: E402
from training.dataset_config import ConfigError, default_config_path  # noqa: E402

MODEL = WELD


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
        weights = str(best)

    if best and not args.no_publish and stages[-1].role == "finetune":
        runner.publish(config, best)
    return 0


def train_welding_model(api_key: str | None = None) -> int:
    """Pre-Slice-5 entry point: the Roboflow corpus, seven classes."""
    if api_key:
        import os

        os.environ.setdefault("ROBOFLOW_API_KEY", api_key)
    return main(["--dataset-config", str(default_config_path(MODEL, variant="roboflow-legacy"))])


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
