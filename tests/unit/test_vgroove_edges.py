"""Task 1b.5 — ROI crop, Otsu-derived Canny, HoughLinesP.

Spec: Requirement "Edge Detection and Line Extraction".
Design: `Module B Pipeline` steps 4-5 and the "Canny thresholds" ADR.

The capture-time bounding box is the SOLE ROI source; there is no coarse
auto-detection fallback, so a missing box is a caller contract error rather than
a NO MEDIBLE outcome.
"""

from __future__ import annotations

import numpy as np
import pytest

from modules.vgroove import edges
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.unit


def _orientations(segments: np.ndarray) -> np.ndarray:
    return np.degrees(
        np.arctan2(segments[:, 3] - segments[:, 1], segments[:, 2] - segments[:, 0])
    ) % 180.0


def test_crop_uses_the_capture_time_bounding_box():
    x, y, w, h = fx.ROI_BBOX

    roi = edges.crop(fx.in_range_capture(), fx.ROI_BBOX)

    assert roi.shape[:2] == (h, w)


def test_bounding_box_is_required():
    with pytest.raises(ValueError, match="bounding box"):
        edges.crop(fx.in_range_capture(), None)


def test_bounding_box_must_lie_inside_the_frame():
    with pytest.raises(ValueError, match="bounding box"):
        edges.crop(fx.in_range_capture(), (500, 400, 400, 400))


def test_canny_thresholds_are_otsu_derived_with_the_designed_ratio():
    roi = edges.crop(fx.in_range_capture(), fx.ROI_BBOX)
    gray = edges.to_blurred_gray(roi)

    low, high = edges.otsu_canny_thresholds(gray)

    assert high > 0
    assert low == pytest.approx(0.5 * high)


def test_thresholds_are_scoped_to_the_roi_not_the_whole_frame():
    """The white ArUco patch outside the ROI must not move the threshold."""
    capture = fx.in_range_capture()

    roi_thresholds = edges.otsu_canny_thresholds(
        edges.to_blurred_gray(edges.crop(capture, fx.ROI_BBOX))
    )
    frame_thresholds = edges.otsu_canny_thresholds(edges.to_blurred_gray(capture))

    assert roi_thresholds != frame_thresholds


def test_segments_are_returned_in_full_frame_coordinates():
    segments = edges.extract_segments(fx.in_range_capture(), fx.ROI_BBOX)
    x, y, w, h = fx.ROI_BBOX

    assert len(segments) >= 2
    assert segments[:, [0, 2]].min() >= x
    assert segments[:, [1, 3]].min() >= y


def test_both_bevel_faces_are_extracted_as_candidate_lines():
    segments = edges.extract_segments(fx.in_range_capture(), fx.ROI_BBOX)
    orientations = _orientations(segments)

    assert np.any(np.abs(orientations - 60.0) < 5.0)
    assert np.any(np.abs(orientations - 120.0) < 5.0)


def test_marker_outside_the_box_contributes_no_segments():
    """The marker quiet zone is the strongest edge in the frame; the ROI crop is
    what keeps it out of the candidate set."""
    segments = edges.extract_segments(fx.in_range_capture(), fx.ROI_BBOX)
    marker_x, marker_y = fx.MARKER_ORIGIN

    assert segments[:, [0, 2]].min() > marker_x + fx.MARKER_SIDE_PX
