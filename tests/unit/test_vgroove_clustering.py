"""Tasks 1b.6 / 1b.7 — angular-separation clustering, bevel vertex, atan2 angle.

Spec: Requirements "Line Clustering and Bevel-Vertex Extrapolation" (both
scenarios) and "Angle Computation via atan2".
Design: `Module B Pipeline` steps 6-8.

``test_rotated_joint_still_yields_two_bevel_clusters`` is the REGRESSION TEST for
the clustering fix: at 35 deg of in-frame rotation both bevel faces share the
same slope sign, so slope-sign clustering merges them into one cluster and
reports a false "bevel vertex not visible". It must fail if anyone reintroduces
slope-sign clustering, even as a fallback.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from modules.vgroove import clustering, edges
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.unit

BOUNDS = fx.ROI_BBOX


def _segment(x: float, y: float, angle_deg: float, length: float) -> list:
    theta = math.radians(angle_deg)
    return [x, y, x + length * math.cos(theta), y + length * math.sin(theta)]


def _fan(angle_deg: float, count: int, base_x: float, base_y: float) -> list:
    return [
        _segment(base_x + 3 * i, base_y + 3 * i, angle_deg, 80.0) for i in range(count)
    ]


# --- angular primitives ---------------------------------------------------


def test_orientation_is_reported_modulo_180_degrees():
    assert clustering.orientation_deg(_segment(0, 0, 30, 50)) == pytest.approx(30.0)
    assert clustering.orientation_deg(_segment(0, 0, 210, 50)) == pytest.approx(30.0)


def test_angular_distance_wraps_across_the_180_degree_seam():
    assert clustering.angular_distance(10.0, 170.0) == pytest.approx(20.0)
    assert clustering.angular_distance(60.0, 120.0) == pytest.approx(60.0)


# --- clustering -----------------------------------------------------------


def test_segments_within_the_threshold_join_one_cluster():
    segments = np.array(_fan(60.0, 4, 100, 100), dtype=np.float64)

    clusters = clustering.cluster_by_angular_separation(segments)

    assert len(clusters) == 1


def test_segments_separated_by_more_than_the_threshold_split():
    segments = np.array(
        _fan(60.0, 3, 100, 100) + _fan(120.0, 3, 300, 100), dtype=np.float64
    )

    clusters = clustering.cluster_by_angular_separation(segments)

    assert len(clusters) == 2


@pytest.mark.parametrize("rotation", [0.0, 20.0, 35.0, 80.0, 125.0])
def test_clustering_is_agnostic_to_in_frame_rotation(rotation):
    """Same two clusters at every frame rotation, including the slope-sign traps."""
    segments = np.array(
        _fan(60.0 + rotation, 3, 100, 100) + _fan(120.0 + rotation, 3, 300, 100),
        dtype=np.float64,
    )

    assert len(clustering.cluster_by_angular_separation(segments)) == 2


def test_default_minimum_angular_separation_is_twenty_degrees():
    assert clustering.MIN_ANGULAR_SEPARATION_DEG == 20.0


# --- bevel geometry on real captures --------------------------------------


def test_bevel_geometry_from_a_straight_on_capture():
    segments = edges.extract_segments(fx.in_range_capture(), fx.ROI_BBOX)

    geometry = clustering.find_bevel_geometry(segments, BOUNDS)

    assert geometry is not None
    assert geometry.included_angle_deg == pytest.approx(60.0, abs=1.5)


def test_bevel_vertex_matches_the_rendered_intersection():
    segments = edges.extract_segments(fx.in_range_capture(), fx.ROI_BBOX)

    geometry = clustering.find_bevel_geometry(segments, BOUNDS)
    expected_x, expected_y = fx.vertex_xy(60.0, 2.5)

    assert geometry.vertex[0] == pytest.approx(expected_x, abs=2.0)
    assert geometry.vertex[1] == pytest.approx(expected_y, abs=3.0)


def test_angle_is_computed_for_an_out_of_range_joint_too():
    """A 70 deg joint is still MEASURABLE — out of tolerance is not unmeasurable."""
    segments = edges.extract_segments(fx.angle_out_of_range_capture(), fx.ROI_BBOX)

    geometry = clustering.find_bevel_geometry(segments, BOUNDS)

    assert geometry.included_angle_deg == pytest.approx(70.0, abs=1.5)


def test_rotated_joint_still_yields_two_bevel_clusters():
    """REGRESSION: 35 deg rotation puts both bevels in the same slope-sign half.

    ``tan`` of both fitted bevel orientations is negative here, so slope-sign
    clustering would produce a single cluster and a false NO MEDIBLE.
    """
    segments = edges.extract_segments(fx.rotated_capture(), fx.ROI_BBOX)

    geometry = clustering.find_bevel_geometry(segments, BOUNDS)

    assert geometry is not None
    slopes = [
        math.tan(math.radians(line.orientation_deg))
        for line in (geometry.line_a, geometry.line_b)
    ]
    assert slopes[0] * slopes[1] > 0, "fixture no longer exercises the slope-sign trap"
    assert geometry.included_angle_deg == pytest.approx(60.0, abs=2.0)


# --- failure branches -----------------------------------------------------


def test_single_cluster_yields_no_geometry():
    segments = edges.extract_segments(fx.single_bevel_capture(), fx.ROI_BBOX)

    assert clustering.find_bevel_geometry(segments, BOUNDS) is None


def test_lines_that_do_not_converge_inside_the_frame_yield_no_geometry():
    segments = np.array(
        _fan(88.0, 3, 200, 100) + _fan(112.0, 3, 260, 100), dtype=np.float64
    )

    assert clustering.find_bevel_geometry(segments, (0, 0, 40, 40)) is None


def test_parallel_clusters_cannot_form_a_vertex():
    segments = np.array(
        _fan(60.0, 3, 100, 100) + _fan(60.5, 3, 300, 100), dtype=np.float64
    )

    assert clustering.find_bevel_geometry(segments, BOUNDS) is None


# --- the vertex is an ANGLE REFERENCE ONLY --------------------------------


def test_the_bevel_vertex_has_a_mathematically_zero_gap():
    """Both fitted bevel lines pass through the vertex by construction.

    This is the whole reason the vertex must never be used to measure the root
    gap: the "gap" there is identically zero regardless of the real joint.
    """
    segments = edges.extract_segments(fx.in_range_capture(), fx.ROI_BBOX)
    geometry = clustering.find_bevel_geometry(segments, BOUNDS)

    for line in (geometry.line_a, geometry.line_b):
        assert clustering.distance_to_line(geometry.vertex, line) == pytest.approx(
            0.0, abs=1e-6
        )
