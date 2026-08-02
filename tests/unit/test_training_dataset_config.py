"""Per-model dataset assignment: schema, invariants, shipped configs (tasks 5.1-5.3).

Design: "Retraining Slice" — "use **per-model dataset assignment** (surface model
= GC10-DET/NEU-DET surface classes; weld model = Kaggle Welding Defect) rather
than a forced merge that would collapse incompatible labels."

That ADR is the reason this module exists. The interesting assertions below are
the ones that make the forced merge UNEXPRESSIBLE: there is no class-remapping
field in the schema, and the dataset that defines the served labels must carry
exactly the served taxonomy. A dataset with a different taxonomy can only enter
a run as a `pretrain` stage, i.e. as feature-level augmentation whose labels are
thrown away before the serving head is fine-tuned.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from api.services import model_catalog
from training.dataset_config import (
    ROLE_FINETUNE,
    ROLE_PRETRAIN,
    ConfigError,
    default_config_path,
    load_config,
)

pytestmark = pytest.mark.unit

GC10_CLASSES = (
    "Punching",
    "Weld_line",
    "Crescent_gap",
    "Water_spot",
    "Oil_spot",
    "Silk_spot",
    "Inclusion",
    "Rolled_pit",
    "Crease",
    "Waist_folding",
)


def write_config(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "cfg.yaml"
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


MINIMAL = """
    model: weld
    base_weights: yolov8n.pt
    run_name: t
    serving_taxonomy: [a, b]
    datasets:
      main:
        name: Main
        source: "kaggle:owner/slug"
        format: yolo
        classes: [a, b]
    stages:
      - role: finetune
        dataset: main
        epochs: 50
"""


# --- shipped surface config -------------------------------------------------


def test_the_surface_config_serves_the_gc10_taxonomy():
    config = load_config(default_config_path(model_catalog.SURFACE))

    assert config.model == model_catalog.SURFACE
    assert config.serving_taxonomy == GC10_CLASSES
    assert config.finetune_stage().dataset == "gc10_det"
    assert config.dataset("gc10_det").classes == GC10_CLASSES


def test_neu_det_is_pretraining_only_and_never_reaches_the_served_labels():
    """The taxonomy decision, asserted rather than only documented.

    NEU-DET's 6 hot-rolled-strip classes are NOT a subset of GC10-DET's 10, and
    only `Inclusion` is even nominally shared. Folding them together needs a
    lossy mapping, which the design's per-model-assignment ADR forbids — so
    NEU-DET runs as a `pretrain` stage and GC10-DET alone defines the head.
    """
    config = load_config(default_config_path(model_catalog.SURFACE))
    neu = config.dataset("neu_det")

    stage = next(s for s in config.stages if s.dataset == "neu_det")
    assert stage.role == ROLE_PRETRAIN
    assert len(neu.classes) == 6
    assert set(neu.classes) - set(config.serving_taxonomy)
    # ...and the pretrain stage runs BEFORE the stage that fixes the taxonomy.
    assert config.stages[-1].role == ROLE_FINETUNE


def test_the_surface_run_writes_the_weights_the_catalog_serves():
    config = load_config(default_config_path(model_catalog.SURFACE))
    assert config.weights_target() == model_catalog.torch_path(model_catalog.SURFACE)


# --- shipped weld configs ---------------------------------------------------


def test_the_weld_config_targets_the_kaggle_three_class_dataset():
    config = load_config(default_config_path(model_catalog.WELD))

    assert config.model == model_catalog.WELD
    assert len(config.serving_taxonomy) == 3
    assert config.finetune_stage().dataset == "kaggle_welding_defect"
    assert config.dataset("kaggle_welding_defect").source.startswith("kaggle:")
    assert config.weights_target() == model_catalog.torch_path(model_catalog.WELD)


def test_the_legacy_roboflow_weld_config_still_loads_with_its_own_taxonomy():
    """`train_model.py`'s pre-Slice-5 behaviour stays reproducible, not deleted."""
    config = load_config(default_config_path(model_catalog.WELD, variant="roboflow-legacy"))

    assert config.model == model_catalog.WELD
    assert len(config.serving_taxonomy) == 7
    assert config.dataset("roboflow_welding").source.startswith("roboflow:")


def test_every_shipped_config_declares_its_dataset_versions_unpinned_for_now():
    """Task 5.1 is a promise to record versions AT TRAINING TIME, not to invent them."""
    for path in (
        default_config_path(model_catalog.SURFACE),
        default_config_path(model_catalog.WELD),
    ):
        config = load_config(path)
        for spec in config.datasets.values():
            assert spec.version is None, "a fabricated version pin slipped into a shipped config"


# --- invariants that make a lossy merge unexpressible -----------------------


def test_a_class_remapping_field_is_rejected_outright(tmp_path):
    path = write_config(
        tmp_path,
        MINIMAL.replace(
            "        classes: [a, b]",
            "        classes: [a, b]\n        class_map: {a: b}",
        ),
    )
    with pytest.raises(ConfigError, match="merge"):
        load_config(path)


def test_the_finetune_dataset_must_carry_exactly_the_served_taxonomy(tmp_path):
    path = write_config(tmp_path, MINIMAL.replace("classes: [a, b]", "classes: [a, c]"))
    with pytest.raises(ConfigError, match="serving_taxonomy"):
        load_config(path)


TWO_STAGE = """
    model: weld
    base_weights: yolov8n.pt
    run_name: t
    serving_taxonomy: [a, b]
    datasets:
      helper:
        name: Helper
        source: "kaggle:owner/helper"
        format: voc-xml
        classes: [x, y, z]
      main:
        name: Main
        source: "kaggle:owner/slug"
        format: yolo
        classes: [a, b]
    stages:
      - role: pretrain
        dataset: helper
        epochs: 10
      - role: finetune
        dataset: main
        epochs: 50
"""


def test_a_pretrain_stage_may_carry_a_taxonomy_the_served_model_never_emits(tmp_path):
    config = load_config(write_config(tmp_path, TWO_STAGE))

    assert [s.role for s in config.stages] == [ROLE_PRETRAIN, ROLE_FINETUNE]
    assert config.dataset("helper").classes == ("x", "y", "z")
    assert config.serving_taxonomy == ("a", "b")


def test_the_finetune_stage_must_be_last(tmp_path):
    reversed_stages = TWO_STAGE.replace(
        """      - role: pretrain
        dataset: helper
        epochs: 10
      - role: finetune
        dataset: main
        epochs: 50""",
        """      - role: finetune
        dataset: main
        epochs: 50
      - role: pretrain
        dataset: helper
        epochs: 10""",
    )
    with pytest.raises(ConfigError, match="last"):
        load_config(write_config(tmp_path, reversed_stages))


# --- ordinary schema validation ---------------------------------------------


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (("model: weld", "model: bicycle"), "model"),
        (("        dataset: main", "        dataset: nope"), "unknown dataset"),
        (("        epochs: 50", "        epochs: 0"), "epochs"),
        (("    serving_taxonomy: [a, b]", "    serving_taxonomy: []"), "serving_taxonomy"),
        (("      - role: finetune", "      - role: pretrain"), "exactly one"),
    ],
)
def test_schema_violations_raise_config_error(tmp_path, mutation, message):
    old, new = mutation
    path = write_config(tmp_path, MINIMAL.replace(old, new))
    with pytest.raises(ConfigError, match=message):
        load_config(path)


def test_a_missing_config_file_names_the_path(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "absent.yaml")


def test_active_stages_honours_the_enabled_flag(tmp_path):
    path = write_config(
        tmp_path,
        MINIMAL.replace(
            "        epochs: 50",
            "        epochs: 50\n        enabled: false",
        ),
    )
    config = load_config(path)
    assert config.stages[0].enabled is False
    assert config.active_stages() == ()
    assert config.active_stages(roles=(ROLE_FINETUNE,)) == ()


def test_describe_lists_every_stage_and_its_dataset():
    config = load_config(default_config_path(model_catalog.SURFACE))
    text = config.describe()
    assert "gc10_det" in text
    assert "neu_det" in text
    assert "surface_model.pt" in text
