"""Tasks 1b.10 / 1b.11 — NO MEDIBLE decision tree and the public API.

Spec: Requirements "RECHAZADO vs NO MEDIBLE Distinction" (both scenarios) and
"Single-V Scope".
Design: `Module B Pipeline` steps 11-12, `Interfaces / Contracts`.
"""

from __future__ import annotations

import pytest

import modules.vgroove as vgroove
from modules.vgroove import UnsupportedBevelTypeError, Verdict
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.unit

BBOX = fx.ROI_BBOX


def _inspect(capture, **kwargs):
    return vgroove.inspect(capture, BBOX, **kwargs)


# --- measurable outcomes --------------------------------------------------


def test_in_range_joint_is_aprobado_with_real_values():
    outcome = _inspect(fx.in_range_capture())

    assert outcome.verdict == Verdict.APROBADO
    assert outcome.cause is None
    assert outcome.fired_rules == []
    assert outcome.angle_deg == pytest.approx(60.0, abs=1.5)
    assert outcome.root_gap_mm == pytest.approx(2.5, abs=0.2)
    assert outcome.K_px_mm == pytest.approx(fx.expected_k_px_mm(), rel=0.03)


def test_out_of_tolerance_angle_is_rechazado_never_no_medible():
    outcome = _inspect(fx.angle_out_of_range_capture())

    assert outcome.verdict == Verdict.RECHAZADO
    assert outcome.cause is None
    assert outcome.fired_rules == ["included angle out of AWS D1.1 range (55-65°)"]
    assert outcome.angle_deg == pytest.approx(70.0, abs=1.5)


def test_out_of_tolerance_gap_is_rechazado_never_no_medible():
    outcome = _inspect(fx.gap_out_of_range_capture())

    assert outcome.verdict == Verdict.RECHAZADO
    assert outcome.cause is None
    assert outcome.fired_rules == ["root gap out of AWS D1.1 range (2.0-3.0mm)"]
    assert outcome.root_gap_mm == pytest.approx(3.5, abs=0.2)


# --- NO MEDIBLE decision tree --------------------------------------------


def test_blurry_capture_short_circuits_before_calibration():
    outcome = _inspect(fx.blurry_capture())

    assert outcome.verdict == Verdict.NO_MEDIBLE
    assert outcome.cause == "image blurry"
    assert outcome.K_px_mm is None


def test_missing_reference_object():
    outcome = _inspect(fx.capture_without_marker())

    assert outcome.cause == "reference object not found"
    assert outcome.K_px_mm is None


def test_insufficient_resolution_attempts_no_geometry():
    outcome = _inspect(fx.low_resolution_capture())

    assert outcome.cause == "insufficient resolution"
    assert outcome.K_px_mm is not None and outcome.K_px_mm < 5.0
    assert outcome.angle_deg is None
    assert outcome.root_gap_mm is None


def test_bevel_vertex_not_visible():
    outcome = _inspect(fx.single_bevel_capture())

    assert outcome.cause == "bevel vertex not visible"


def test_root_face_edges_not_found():
    outcome = _inspect(fx.no_root_face_capture())

    assert outcome.cause == "root-face edges not found"


def test_strongly_rotated_joint_is_unmeasurable_not_rejected():
    """Documented limit: clustering is rotation-agnostic, but the root faces
    must be near-vertical, so a 35 deg in-frame rotation is NO MEDIBLE — never
    RECHAZADO, because no gap was ever measured."""
    outcome = _inspect(fx.rotated_capture(rotation_deg=35.0))

    assert outcome.verdict == Verdict.NO_MEDIBLE
    assert outcome.cause == "root-face edges not found"
    assert outcome.fired_rules == []


def test_mild_rotation_is_still_measurable():
    outcome = _inspect(fx.rotated_capture(rotation_deg=6.0))

    assert outcome.verdict == Verdict.APROBADO
    assert outcome.angle_deg == pytest.approx(60.0, abs=2.0)


# --- contract errors, distinct from NO MEDIBLE ----------------------------


def test_capture_time_bounding_box_is_required():
    with pytest.raises(ValueError, match="bounding box"):
        vgroove.inspect(fx.in_range_capture(), None)


def test_non_single_v_bevel_is_unsupported_not_no_medible():
    with pytest.raises(UnsupportedBevelTypeError):
        _inspect(fx.in_range_capture(), bevel_type="double-u")


# --- invariants -----------------------------------------------------------


ALL_FIXTURES = [
    ("in-range", fx.in_range_capture),
    ("angle-out", fx.angle_out_of_range_capture),
    ("gap-out", fx.gap_out_of_range_capture),
    ("blurry", fx.blurry_capture),
    ("no-marker", fx.capture_without_marker),
    ("low-res", fx.low_resolution_capture),
    ("single-bevel", fx.single_bevel_capture),
    ("no-root-face", fx.no_root_face_capture),
]


@pytest.mark.parametrize("label,make", ALL_FIXTURES, ids=[f[0] for f in ALL_FIXTURES])
def test_rechazado_and_no_medible_are_never_conflated(label, make):
    outcome = _inspect(make())

    if outcome.verdict == Verdict.NO_MEDIBLE:
        assert outcome.cause is not None
        assert outcome.fired_rules == []
        assert outcome.angle_deg is None and outcome.root_gap_mm is None
    else:
        assert outcome.cause is None
        assert outcome.angle_deg is not None and outcome.root_gap_mm is not None
        assert (outcome.verdict == Verdict.RECHAZADO) == bool(outcome.fired_rules)
