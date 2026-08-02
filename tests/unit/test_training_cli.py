"""Argument parsing and `--dry-run` planning for both training scripts (5.2, 5.3).

There is deliberately NO test that trains anything: a real run is a multi-hour
GPU job that the design puts outside CI. What is cheap and worth protecting is
everything that happens BEFORE the first epoch — config resolution, stage
selection, overrides, and the pin check — because that is what silently trains
the wrong model on the wrong dataset for four hours.

`--dry-run` therefore has to reach the end of the plan without importing
`ultralytics` or `kagglehub`; the sentinel assertions below enforce it.
"""

from __future__ import annotations

import pytest

import train_model
import train_surface_model
from api.services import model_catalog

pytestmark = pytest.mark.unit

SCRIPTS = (
    pytest.param(train_surface_model, model_catalog.SURFACE, id="surface"),
    pytest.param(train_model, model_catalog.WELD, id="weld"),
)


@pytest.fixture(autouse=True)
def never_train(monkeypatch):
    """Any script that reaches real work during a dry run fails loudly."""

    def boom(*_args, **_kwargs):  # pragma: no cover - only runs on failure
        raise AssertionError("dry run reached real dataset/training work")

    for module in (train_surface_model, train_model):
        monkeypatch.setattr(module, "prepare_stage_data", boom)
        monkeypatch.setattr(module, "train_stage", boom)


@pytest.mark.parametrize(("script", "model"), SCRIPTS)
def test_dry_run_prints_the_plan_and_exits_zero(script, model, capsys):
    assert script.main(["--dry-run"]) == 0

    out = capsys.readouterr().out
    assert model in out
    assert "finetune" in out
    assert str(model_catalog.torch_path(model).name) in out


@pytest.mark.parametrize(("script", "model"), SCRIPTS)
def test_dry_run_warns_that_dataset_versions_are_not_pinned_yet(script, model, capsys):
    script.main(["--dry-run"])
    assert "UNPINNED" in capsys.readouterr().out


@pytest.mark.parametrize(("script", "model"), SCRIPTS)
def test_require_pinned_refuses_to_plan_an_unreproducible_run(script, model, capsys):
    assert script.main(["--dry-run", "--require-pinned"]) == 1
    assert "docs/metrics.md" in capsys.readouterr().out


def test_the_surface_dry_run_plans_neu_pretraining_before_gc10_finetuning(capsys):
    train_surface_model.main(["--dry-run"])
    out = capsys.readouterr().out
    assert out.index("neu_det") < out.index("gc10_det")


def test_stages_finetune_reproduces_the_legacy_single_dataset_run(capsys):
    """The pre-Slice-5 invocation is still available, by name."""
    train_surface_model.main(["--dry-run", "--stages", "finetune"])
    out = capsys.readouterr().out
    assert "gc10_det" in out
    assert "neu_det" not in out


def test_epochs_override_applies_to_every_selected_stage(capsys):
    train_surface_model.main(["--dry-run", "--epochs", "3"])
    out = capsys.readouterr().out
    assert "epochs=3" in out
    assert "epochs=50" not in out


def test_dataset_config_points_the_weld_script_at_the_legacy_roboflow_taxonomy(capsys):
    path = train_model.default_config_path(model_catalog.WELD, variant="roboflow-legacy")
    assert train_model.main(["--dry-run", "--dataset-config", str(path)]) == 0
    assert "roboflow_welding" in capsys.readouterr().out


def test_a_config_for_the_other_model_is_rejected(capsys):
    surface = train_surface_model.default_config_path(model_catalog.SURFACE)
    assert train_model.main(["--dry-run", "--dataset-config", str(surface)]) == 1
    assert "surface" in capsys.readouterr().err.lower()


def test_a_broken_config_exits_one_instead_of_raising(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("model: surface\n", encoding="utf-8")
    assert train_surface_model.main(["--dry-run", "--dataset-config", str(bad)]) == 1
    assert capsys.readouterr().err
