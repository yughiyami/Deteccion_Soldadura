"""Full synthetic fixture matrix for Module A (task 1a.13).

One parametrized sweep over every acceptance branch: known contamination above
and below both thresholds, the both-rules-fire case, and each of the four
NO MEDIBLE causes. Measured percentages are asserted against the fixtures'
ground truth so a silent drift in the ΔE2000 / morphology chain fails here.
"""

from __future__ import annotations

import pytest

import modules.contaminant as contaminant
from modules.contaminant import PatternCaptureError, create_golden_pattern
from tests.unit.fixtures import contaminant as fx

pytestmark = pytest.mark.unit

GLOBAL_RULE = "global area rule (AWS D1.1, threshold=2.0%)"
CRITICAL_RULE = "critical sub-zone rule (threshold=0.5%)"

APROBADO = contaminant.Verdict.APROBADO
RECHAZADO = contaminant.Verdict.RECHAZADO
NO_MEDIBLE = contaminant.Verdict.NO_MEDIBLE


@pytest.fixture(scope="module")
def pattern():
    return fx.golden_pattern()


# (label, capture factory, verdict, cause, fired rules, expected global %,
#  expected critical %)
MATRIX = [
    ("clean", lambda: fx.clean_capture(), APROBADO, None, [], 0.0, 0.0),
    (
        "global-below-2pct",
        lambda: fx.contaminated_capture(global_pct=1.0),
        APROBADO,
        None,
        [],
        1.0,
        0.0,
    ),
    (
        "global-just-above-2pct",
        lambda: fx.contaminated_capture(global_pct=2.1),
        RECHAZADO,
        None,
        [GLOBAL_RULE],
        2.1,
        0.0,
    ),
    (
        "global-well-above-2pct",
        lambda: fx.contaminated_capture(global_pct=3.0),
        RECHAZADO,
        None,
        [GLOBAL_RULE],
        3.0,
        0.0,
    ),
    (
        "critical-below-0.5pct",
        lambda: fx.contaminated_capture(critical_pct=0.2),
        APROBADO,
        None,
        [],
        None,
        0.28,
    ),
    (
        "critical-above-0.5pct-only",
        lambda: fx.contaminated_capture(critical_pct=2.0),
        RECHAZADO,
        None,
        [CRITICAL_RULE],
        None,
        2.0,
    ),
    (
        "both-rules-fire",
        lambda: fx.contaminated_capture(global_pct=3.0, critical_pct=2.0),
        RECHAZADO,
        None,
        [GLOBAL_RULE, CRITICAL_RULE],
        None,
        2.0,
    ),
    (
        "no-medible-marker-not-found",
        lambda: fx.capture_without_marker(),
        NO_MEDIBLE,
        "reference marker not found in capture",
        [],
        None,
        None,
    ),
    (
        "no-medible-alignment-tolerance",
        lambda: fx.misaligned_capture(shift_px=14),
        NO_MEDIBLE,
        "alignment error exceeds tolerance",
        [],
        None,
        None,
    ),
    (
        "no-medible-insufficient-valid-area",
        lambda: fx.specular_capture(coverage=0.60),
        NO_MEDIBLE,
        "specular area exceeds threshold (insufficient valid area)",
        [],
        None,
        None,
    ),
]


@pytest.mark.parametrize(
    "label,make_capture,verdict,cause,fired,expected_global,expected_critical",
    MATRIX,
    ids=[row[0] for row in MATRIX],
)
def test_fixture_matrix(
    pattern, label, make_capture, verdict, cause, fired, expected_global, expected_critical
):
    result = contaminant.inspect(make_capture(), pattern)

    assert result.verdict == verdict
    assert result.cause == cause
    assert result.fired_rules == fired

    if expected_global is not None:
        assert result.global_area_pct == pytest.approx(expected_global, abs=0.35)
    if expected_critical is not None:
        assert result.critical_area_pct == pytest.approx(expected_critical, abs=0.35)
    if verdict == NO_MEDIBLE:
        assert result.global_area_pct is None
        assert result.critical_area_pct is None


def test_fixture_matrix_covers_the_fourth_no_medible_cause(pattern):
    """"pattern not selected" needs no capture fixture — it is the None case."""
    result = contaminant.inspect(fx.clean_capture(), None)

    assert result.verdict == NO_MEDIBLE
    assert result.cause == "pattern not selected"


def test_every_no_medible_cause_is_reachable_from_the_matrix(pattern):
    reached = {contaminant.inspect(fx.clean_capture(), None).cause}
    reached.update(
        contaminant.inspect(make_capture(), pattern).cause
        for _, make_capture, verdict, _, _, _, _ in MATRIX
        if verdict == NO_MEDIBLE
    )

    assert reached == set(contaminant.NO_MEDIBLE_CAUSES)


# --- Golden-pattern capture-time validation (design precondition) ---------


def test_golden_pattern_without_aruco_marker_is_rejected_and_not_stored():
    with pytest.raises(PatternCaptureError, match="no ArUco marker in reference image"):
        create_golden_pattern(
            fx.golden_pattern_image(with_marker=False), roi=fx.ROI
        )
