"""Config guard: CI must never train a model (task 5.6).

Spec `welding-inspection`, "Mandatory Model Retraining" / scenario "CI does not
run training": *"WHEN the CI pipeline executes THEN it SHALL NOT perform model
training, only tests against committed artifacts."*

Same shape as the `--workers 1` (3a), OpenCV (3b), thin-client (4a) and
WeasyPrint (4b) guards. There is NO CI pipeline in this repository today, so the
invariant is currently trivially true — and that is exactly when a guard is
worth writing, because the day somebody adds `.github/workflows/ci.yml` the
cheapest thing in the world is to paste `python train_surface_model.py` into it
and burn a runner for six hours (or, worse, commit weights nobody reviewed).
This test starts enforcing the moment a workflow file appears.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
METRICS_DOC = REPO_ROOT / "docs" / "metrics.md"

#: Directories a CI provider reads. Adding one is the trigger for this guard.
CI_GLOBS = (
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    ".gitlab-ci.yml",
    ".circleci/config.yml",
    "azure-pipelines.yml",
    "Jenkinsfile",
)

#: A training invocation, however it is spelled. `model.train(` covers a python
#: -c one-liner; `yolo train` covers the Ultralytics CLI.
TRAINING_PATTERNS = (
    re.compile(r"train_surface_model\.py"),
    re.compile(r"\btrain_model\.py"),
    re.compile(r"\.train\s*\("),
    re.compile(r"\byolo\s+(detect\s+)?train\b"),
    re.compile(r"\bkagglehub\b"),
    re.compile(r"\bRoboflow\b"),
)


def ci_files() -> list[Path]:
    found: list[Path] = []
    for pattern in CI_GLOBS:
        found.extend(sorted(REPO_ROOT.glob(pattern)))
    return found


def test_no_ci_definition_ever_invokes_training():
    offenders = []
    for path in ci_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in TRAINING_PATTERNS:
            if pattern.search(text):
                offenders.append(f"{path.relative_to(REPO_ROOT)}: /{pattern.pattern}/")
    assert not offenders, (
        "CI must only run tests against committed artifacts; training runs "
        "outside CI (spec: 'CI does not run training'). Offending lines: "
        + "; ".join(offenders)
    )


def test_the_absence_of_a_ci_pipeline_is_recorded_rather_than_assumed():
    """If there is no CI, task 5.6 is satisfied by SAYING SO in writing."""
    text = METRICS_DOC.read_text(encoding="utf-8")
    assert "## CI and Training" in text
    if not ci_files():
        assert "no CI pipeline" in text


def test_the_metrics_document_carries_the_sections_slice_5_must_fill():
    text = METRICS_DOC.read_text(encoding="utf-8")
    for heading in (
        "## Dataset Provenance",
        "## Class Taxonomy Handling",
        "## Before / After Metrics",
        "## CI and Training",
    ):
        assert heading in text, f"docs/metrics.md lost the {heading!r} section"
