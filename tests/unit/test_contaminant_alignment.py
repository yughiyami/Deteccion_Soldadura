"""ArUco homography alignment gate.

Spec: Requirement "Spatial Alignment via ArUco Homography" (all 4 scenarios).
Design: `Module A Pipeline` step 1.
"""

from __future__ import annotations

import numpy as np
import pytest

from modules.contaminant import alignment
from tests.unit.fixtures import contaminant as fx

pytestmark = pytest.mark.unit


def test_default_reprojection_tolerance_is_2_px():
    assert alignment.DEFAULT_REPROJECTION_TOLERANCE_PX == 2.0


def test_detect_markers_finds_the_rendered_aruco_markers():
    markers = alignment.detect_markers(fx.golden_pattern_image())

    assert sorted(markers) == sorted(mid for mid, _, _ in fx.MARKER_PLACEMENTS)
    for corners in markers.values():
        assert corners.shape == (4, 2)


def test_detect_markers_returns_empty_when_no_marker_is_present():
    assert alignment.detect_markers(fx.capture_without_marker()) == {}


# --- Scenario: Capture aligned successfully -------------------------------


def test_capture_aligned_successfully():
    reference = fx.golden_pattern_image()
    capture = fx.clean_capture()

    result = alignment.align(capture, reference)

    assert result.aligned is True
    assert result.failure is None
    assert result.reprojection_error_px <= alignment.DEFAULT_REPROJECTION_TOLERANCE_PX
    assert result.warped.shape == reference.shape
    assert result.coverage.dtype == bool
    assert result.coverage.all()


def test_warped_capture_lands_in_the_pattern_reference_frame():
    reference = fx.golden_pattern_image()
    capture = fx.clean_capture()

    warped = alignment.align(capture, reference).warped

    x, y, w, h = fx.ROI
    delta = np.abs(
        warped[y : y + h, x : x + w].astype(np.int16)
        - reference[y : y + h, x : x + w].astype(np.int16)
    )
    assert float(delta.mean()) < 4.0


def test_small_misalignment_within_tolerance_still_aligns():
    result = alignment.align(
        fx.misaligned_capture(shift_px=4), fx.golden_pattern_image()
    )

    assert result.reprojection_error_px < 2.0
    assert result.aligned is True


# --- Scenario: Reference marker not found in capture ----------------------


def test_marker_not_found_in_capture():
    result = alignment.align(fx.capture_without_marker(), fx.golden_pattern_image())

    assert result.aligned is False
    assert result.failure == alignment.FAILURE_MARKER_NOT_FOUND_IN_CAPTURE
    assert result.warped is None


def test_marker_not_found_in_reference_image_is_a_distinct_failure():
    """Pattern-creation error, NOT the production "marker not found" cause."""
    result = alignment.align(
        fx.clean_capture(), fx.golden_pattern_image(with_marker=False)
    )

    assert result.aligned is False
    assert result.failure == alignment.FAILURE_MARKER_NOT_FOUND_IN_REFERENCE


# --- Scenario: Alignment error exceeds tolerance --------------------------


def test_alignment_error_exceeds_tolerance():
    result = alignment.align(
        fx.misaligned_capture(shift_px=14), fx.golden_pattern_image()
    )

    assert result.aligned is False
    assert result.failure == alignment.FAILURE_TOLERANCE_EXCEEDED
    assert result.reprojection_error_px > 2.0
    assert result.warped is None


def test_tolerance_is_configurable():
    result = alignment.align(
        fx.misaligned_capture(shift_px=14),
        fx.golden_pattern_image(),
        tolerance_px=6.0,
    )

    assert result.aligned is True


def test_tolerance_boundary_is_inclusive():
    """Spec: valid when the error is "at or below" the tolerance."""
    capture = fx.misaligned_capture(shift_px=14)
    reference = fx.golden_pattern_image()
    measured = alignment.align(capture, reference).reprojection_error_px

    result = alignment.align(capture, reference, tolerance_px=measured)

    assert result.aligned is True
