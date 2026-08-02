"""Tasks 1b.3 / 1b.4 — per-image ArUco calibration and the resolution gate.

Spec: Requirements "Per-Image Calibration" (both scenarios) and
"Minimum Resolution Threshold".
Design: `Module B Pipeline` steps 2-3.
"""

from __future__ import annotations

import pytest

from modules.vgroove import calibration
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.unit


def test_k_is_derived_from_the_markers_known_side_length():
    result = calibration.calibrate(
        fx.in_range_capture(), marker_side_mm=fx.MARKER_SIDE_MM
    )

    assert result.found is True
    assert result.marker_id == fx.MARKER_ID
    assert result.k_px_mm == pytest.approx(fx.expected_k_px_mm(), rel=0.03)


def test_k_scales_with_the_declared_real_world_side_length():
    """K is px/mm, so declaring twice the side length halves K."""
    capture = fx.in_range_capture()

    single = calibration.calibrate(capture, marker_side_mm=fx.MARKER_SIDE_MM)
    double = calibration.calibrate(capture, marker_side_mm=2 * fx.MARKER_SIDE_MM)

    assert double.k_px_mm == pytest.approx(single.k_px_mm / 2.0, rel=1e-6)


def test_calibration_is_recomputed_per_capture_and_never_cached():
    """Two captures with different marker renderings must give different K."""
    big = calibration.calibrate(fx.in_range_capture(), marker_side_mm=fx.MARKER_SIDE_MM)
    small = calibration.calibrate(
        fx.low_resolution_capture(), marker_side_mm=fx.MARKER_SIDE_MM
    )

    assert big.k_px_mm > small.k_px_mm


def test_reference_object_not_found():
    result = calibration.calibrate(
        fx.capture_without_marker(), marker_side_mm=fx.MARKER_SIDE_MM
    )

    assert result.found is False
    assert result.k_px_mm is None


def test_resolution_gate_rejects_below_five_px_per_mm():
    assert calibration.meets_minimum_resolution(4.99) is False
    assert calibration.meets_minimum_resolution(5.0) is True
    assert calibration.meets_minimum_resolution(9.0) is True


def test_resolution_gate_threshold_is_configurable():
    assert calibration.meets_minimum_resolution(6.0, minimum_k_px_mm=8.0) is False


def test_low_resolution_fixture_fails_the_gate():
    result = calibration.calibrate(
        fx.low_resolution_capture(), marker_side_mm=fx.MARKER_SIDE_MM
    )

    assert result.found is True
    assert calibration.meets_minimum_resolution(result.k_px_mm) is False
