"""Full synthetic fixture matrix for Module B (task 1b.12).

One parametrized sweep over every acceptance branch: known angle/gap inside and
outside the AWS D1.1 ranges, each of the five NO MEDIBLE causes, the
shallow-bevel case where the root-face band overlaps the bevel faces, and the
rotated-frame case. Measured values are asserted against the fixtures' ground
truth, so silent drift in the Hough/clustering/band chain fails here.
"""

from __future__ import annotations

import pytest

import modules.vgroove as vgroove
from modules.vgroove import Verdict
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.unit

ANGLE_RULE = "included angle out of AWS D1.1 range (55-65°)"
GAP_RULE = "root gap out of AWS D1.1 range (2.0-3.0mm)"

APROBADO = Verdict.APROBADO
RECHAZADO = Verdict.RECHAZADO
NO_MEDIBLE = Verdict.NO_MEDIBLE

# (label, capture factory, verdict, cause, fired rules, angle deg, gap mm)
MATRIX = [
    ("in-range", fx.in_range_capture, APROBADO, None, [], 60.0, 2.5),
    (
        "angle-above-65",
        fx.angle_out_of_range_capture,
        RECHAZADO,
        None,
        [ANGLE_RULE],
        70.0,
        2.5,
    ),
    (
        "gap-above-3.0mm",
        fx.gap_out_of_range_capture,
        RECHAZADO,
        None,
        [GAP_RULE],
        60.0,
        3.5,
    ),
    (
        "gap-below-2.0mm-shallow-bevel",
        fx.shallow_bevel_capture,
        RECHAZADO,
        None,
        [GAP_RULE],
        57.0,
        1.2,
    ),
    (
        "gap-needs-band-widening",
        fx.wide_gap_capture,
        RECHAZADO,
        None,
        [GAP_RULE],
        60.0,
        4.0,
    ),
    ("rotated-6deg", lambda: fx.rotated_capture(rotation_deg=6.0), APROBADO, None, [], 60.0, 2.5),
    ("no-medible-blurry", fx.blurry_capture, NO_MEDIBLE, "image blurry", [], None, None),
    (
        "no-medible-no-reference-object",
        fx.capture_without_marker,
        NO_MEDIBLE,
        "reference object not found",
        [],
        None,
        None,
    ),
    (
        "no-medible-insufficient-resolution",
        fx.low_resolution_capture,
        NO_MEDIBLE,
        "insufficient resolution",
        [],
        None,
        None,
    ),
    (
        "no-medible-bevel-vertex-not-visible",
        fx.single_bevel_capture,
        NO_MEDIBLE,
        "bevel vertex not visible",
        [],
        None,
        None,
    ),
    (
        "no-medible-root-face-edges-not-found",
        fx.no_root_face_capture,
        NO_MEDIBLE,
        "root-face edges not found",
        [],
        None,
        None,
    ),
]


@pytest.mark.parametrize(
    "label,make_capture,verdict,cause,fired,expected_angle,expected_gap",
    MATRIX,
    ids=[row[0] for row in MATRIX],
)
def test_fixture_matrix(
    label, make_capture, verdict, cause, fired, expected_angle, expected_gap
):
    result = vgroove.inspect(make_capture(), fx.ROI_BBOX)

    assert result.verdict == verdict
    assert result.cause == cause
    assert result.fired_rules == fired

    if verdict == NO_MEDIBLE:
        assert result.angle_deg is None
        assert result.root_gap_mm is None
    else:
        assert result.angle_deg == pytest.approx(expected_angle, abs=2.0)
        assert result.root_gap_mm == pytest.approx(expected_gap, abs=0.25)
        assert result.K_px_mm == pytest.approx(fx.expected_k_px_mm(), rel=0.03)


def test_every_no_medible_cause_is_reachable_from_the_matrix():
    reached = {
        vgroove.inspect(make_capture(), fx.ROI_BBOX).cause
        for _, make_capture, verdict, _, _, _, _ in MATRIX
        if verdict == NO_MEDIBLE
    }

    assert reached == set(vgroove.NO_MEDIBLE_CAUSES)


def test_rotated_frame_regression_is_covered_by_the_clustering_suite():
    """The 35 deg case cannot round-trip the pipeline (root faces stop being
    near-vertical), so the slope-sign regression is asserted at the clustering
    level; here we only pin the pipeline's documented behaviour for it."""
    result = vgroove.inspect(fx.rotated_capture(rotation_deg=35.0), fx.ROI_BBOX)

    assert result.verdict == NO_MEDIBLE
    assert result.cause == "root-face edges not found"
