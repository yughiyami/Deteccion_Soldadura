"""Tasks 1b.8 / 1b.9 — root-face edge detection and the root gap.

Spec: Requirements "Root-Face Edge Detection for Gap Measurement" (both
scenarios) and "Acceptance Range — Root Gap".
Design: `Module B Pipeline` steps 9-10.

The root gap is measured from a SEPARATE pair of edges, never from the bevel
vertex: the vertex is where the two bevel lines cross, so its gap is
identically zero (see ``test_vgroove_clustering``).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from modules.vgroove import clustering, edges, root_face
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.unit

BOUNDS = fx.ROI_BBOX


def _geometry(capture):
    segments = edges.extract_segments(capture, fx.ROI_BBOX)
    geometry = clustering.find_bevel_geometry(segments, BOUNDS)
    assert geometry is not None
    return geometry


def _detect(capture, k_px_mm=fx.GEOMETRY_K_PX_MM):
    return root_face.detect_root_faces(capture, _geometry(capture), k_px_mm)


# --- band geometry --------------------------------------------------------


def test_band_half_width_scales_with_k():
    assert root_face.band_half_width_px(20.0) == pytest.approx(30.0)


def test_band_half_width_respects_the_pixel_floor():
    """Near the 5 px/mm resolution floor 1.5 mm is only 7.5 px; the floor keeps
    the band from collapsing and spuriously failing measurable joints."""
    assert root_face.band_half_width_px(5.0) == pytest.approx(15.0)
    assert root_face.N_MIN_PX == 15


def test_band_is_centred_on_the_bevel_vertex():
    band = root_face.band_rect((300.0, 250.0), 15.0, (440, 560))

    assert band == (285, 235, 30, 30)


def test_band_is_clipped_to_the_frame():
    band = root_face.band_rect((5.0, 5.0), 15.0, (440, 560))
    x, y, w, h = band

    assert x == 0 and y == 0
    assert w > 0 and h > 0


def test_reference_line_is_the_bands_vertical_midpoint():
    assert root_face.reference_line_y((285, 235, 30, 30)) == pytest.approx(250.0)


# --- candidate filters ----------------------------------------------------


def test_near_vertical_filter_accepts_within_fifteen_degrees():
    assert root_face.is_near_vertical([100, 0, 100, 40]) is True
    assert root_face.is_near_vertical([100, 0, 110, 40]) is True  # ~14 deg
    assert root_face.is_near_vertical([100, 0, 140, 40]) is False  # 45 deg


def test_a_segment_lying_on_a_bevel_line_is_excluded_as_collinear():
    """A short, noisy Hough fragment of a bevel face can measure near-vertical.

    Both of its endpoints still sit on the bevel line, which is what the
    collinearity exclusion keys on — that is why the check is 'both endpoints
    within tolerance of the line' and not an orientation comparison.
    """
    bevel = clustering.LineFit(
        point=(300.0, 240.0),
        direction=(math.sin(math.radians(30.0)), math.cos(math.radians(30.0))),
        length=200.0,
    )
    on_bevel = [300.0, 240.0, 300.0 + 10 * math.sin(math.radians(30.0)),
                240.0 + 10 * math.cos(math.radians(30.0))]

    assert root_face.is_collinear_with_line(on_bevel, bevel) is True


def test_a_true_root_face_segment_is_not_excluded_by_the_collinearity_check():
    """The root face starts exactly where the bevel line ends, so its upper
    endpoint is ON the bevel line; only the whole segment lying on it counts."""
    bevel = clustering.LineFit(
        point=(290.0, 240.0),
        direction=(-math.sin(math.radians(30.0)), -math.cos(math.radians(30.0))),
        length=200.0,
    )
    root = [290.0, 240.0, 290.0, 270.0]

    assert root_face.is_collinear_with_line(root, bevel) is False


# --- detection on real captures -------------------------------------------


def test_root_gap_is_measured_from_the_root_faces_not_the_vertex():
    result = _detect(fx.in_range_capture())

    assert result is not None
    assert result.gap_px > 0
    assert result.gap_mm == pytest.approx(2.5, abs=0.2)


def test_gap_is_converted_to_millimetres_with_the_per_image_k():
    result = _detect(fx.in_range_capture())

    assert result.gap_mm == pytest.approx(result.gap_px / fx.GEOMETRY_K_PX_MM)


def test_out_of_range_gap_is_still_measurable():
    result = _detect(fx.gap_out_of_range_capture())

    assert result is not None
    assert result.gap_mm == pytest.approx(3.5, abs=0.2)


def test_shallow_bevel_band_overlaps_the_bevel_faces_and_still_measures_the_gap():
    """55 deg bevel + 1.2 mm gap puts the band top ABOVE the root-face tops, so
    the band genuinely contains bevel-face pixels."""
    capture = fx.shallow_bevel_capture()
    result = _detect(capture)

    assert result.band[1] < fx.ROOT_TOP_Y, "band no longer overlaps the bevel faces"
    assert result.gap_mm == pytest.approx(1.2, abs=0.2)


def test_band_is_widened_once_when_the_first_pass_finds_nothing():
    result = _detect(fx.wide_gap_capture())

    assert result is not None
    assert result.widened is True
    assert result.gap_mm == pytest.approx(4.0, abs=0.25)


def test_first_pass_success_does_not_widen():
    assert _detect(fx.in_range_capture()).widened is False


def test_root_face_edges_not_found_returns_none():
    assert _detect(fx.no_root_face_capture()) is None


def test_only_one_root_face_edge_is_not_enough():
    """A band with a single near-vertical edge cannot define a gap."""
    capture = fx.in_range_capture()
    geometry = _geometry(capture)
    vx, vy = geometry.vertex
    capture[:, int(vx) :] = np.asarray(fx.PLATE_BGR, dtype=np.uint8)

    assert root_face.detect_root_faces(capture, geometry, fx.GEOMETRY_K_PX_MM) is None
