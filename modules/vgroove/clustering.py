"""Angular-separation line clustering, bevel-vertex extrapolation, atan2 angle.

Spec: Requirements "Line Clustering and Bevel-Vertex Extrapolation" and
"Angle Computation via atan2".
Design: `Module B Pipeline` steps 6-8.

CLUSTERING IS BY ANGULAR SEPARATION ONLY
----------------------------------------
Segments are grouped by the pairwise separation of their orientation angles
(default threshold 20 deg), modulo 180 deg, and therefore independently of
absolute slope sign and of in-plane frame rotation. **Slope-sign clustering is
forbidden — not even as a fallback.** It assumes a fixed vertex-up/vertex-down
orientation; a joint rotated in frame can put both bevel faces in the same
slope-sign half, which collapses them into one cluster and produces a false
NO MEDIBLE "bevel vertex not visible". Reintroducing it re-opens exactly that
bug (see ``test_rotated_joint_still_yields_two_bevel_clusters``).

THE BEVEL VERTEX IS AN ANGLE/POSITION REFERENCE ONLY
----------------------------------------------------
:attr:`BevelGeometry.vertex` is the intersection of the two extrapolated
bevel-face lines. Both lines pass through it by construction, so the separation
between them there is identically ZERO no matter how wide the real joint is. It
MUST NOT be used to compute the root gap. It exists only to (a) give the included
angle a common apex and (b) centre the root-face search band of
``modules.vgroove.root_face``, which measures the gap from a distinct pair of
edges.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

Point = Tuple[float, float]
Rect = Tuple[int, int, int, int]

#: Minimum orientation difference (deg) between the two bevel-face clusters.
MIN_ANGULAR_SEPARATION_DEG = 20.0


@dataclass(frozen=True)
class LineFit:
    """A length-weighted infinite line fitted through one cluster."""

    #: A point on the line (the length-weighted centroid of the cluster).
    point: Point
    #: Unit direction vector, oriented AWAY from the bevel vertex.
    direction: Point
    #: Total length of the segments that produced the fit.
    length: float

    @property
    def orientation_deg(self) -> float:
        return math.degrees(math.atan2(self.direction[1], self.direction[0])) % 180.0


@dataclass(frozen=True)
class BevelGeometry:
    """The two bevel-face lines, their apex, and the included angle."""

    line_a: LineFit
    line_b: LineFit
    #: Extrapolated apex. ANGLE/POSITION REFERENCE ONLY — never the root gap.
    vertex: Point
    included_angle_deg: float


# --- angular primitives ---------------------------------------------------


def segment_length(segment: Sequence[float]) -> float:
    x1, y1, x2, y2 = segment
    return float(math.hypot(x2 - x1, y2 - y1))


def orientation_deg(segment: Sequence[float]) -> float:
    """Segment orientation in ``[0, 180)`` — direction-agnostic by construction."""
    x1, y1, x2, y2 = segment
    return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0


def angular_distance(a: float, b: float) -> float:
    """Separation between two orientations in ``[0, 90]``, wrapping at 180 deg."""
    delta = abs(float(a) - float(b)) % 180.0
    return min(delta, 180.0 - delta)


def cluster_by_angular_separation(
    segments: np.ndarray,
    min_separation_deg: float = MIN_ANGULAR_SEPARATION_DEG,
) -> List[np.ndarray]:
    """Group segment indices whose orientations stay within the threshold.

    Single-linkage agglomeration over the orientation axis: two segments end up
    in different clusters exactly when every chain between them crosses a gap
    larger than ``min_separation_deg``. Purely angular — no slope sign, no
    assumption about which way the frame is rotated.
    """
    segments = np.asarray(segments, dtype=np.float64).reshape(-1, 4)
    if len(segments) == 0:
        return []

    angles = np.array([orientation_deg(s) for s in segments])
    order = np.argsort(angles)
    sorted_angles = angles[order]

    groups: List[List[int]] = [[int(order[0])]]
    for previous, current in zip(range(len(order) - 1), range(1, len(order))):
        if sorted_angles[current] - sorted_angles[previous] > min_separation_deg:
            groups.append([])
        groups[-1].append(int(order[current]))

    # The orientation axis is circular (180 deg == 0 deg): if the first and last
    # groups are close across the seam they are one cluster.
    if len(groups) > 1 and angular_distance(sorted_angles[0], sorted_angles[-1]) <= (
        min_separation_deg
    ):
        groups[0] = groups[-1] + groups[0]
        groups.pop()

    return [np.array(group, dtype=int) for group in groups]


# --- line fitting ---------------------------------------------------------


def fit_line(segments: np.ndarray) -> LineFit:
    """Length-weighted total-least-squares fit through a cluster of segments."""
    segments = np.asarray(segments, dtype=np.float64).reshape(-1, 4)
    weights = np.array([segment_length(s) for s in segments])
    total = float(weights.sum())

    points = np.vstack([segments[:, 0:2], segments[:, 2:4]])
    point_weights = np.concatenate([weights, weights])
    centroid = (points * point_weights[:, None]).sum(axis=0) / point_weights.sum()

    centred = (points - centroid) * np.sqrt(point_weights)[:, None]
    _, _, vt = np.linalg.svd(centred, full_matrices=False)
    direction = vt[0] / np.linalg.norm(vt[0])

    return LineFit(
        point=(float(centroid[0]), float(centroid[1])),
        direction=(float(direction[0]), float(direction[1])),
        length=total,
    )


def distance_to_line(point: Point, line: LineFit) -> float:
    """Perpendicular distance from ``point`` to the infinite ``line``."""
    dx, dy = line.direction
    px = float(point[0]) - line.point[0]
    py = float(point[1]) - line.point[1]
    return abs(px * dy - py * dx)


def intersect(line_a: LineFit, line_b: LineFit) -> Optional[Point]:
    """Intersection of two infinite lines, or ``None`` when (near-)parallel."""
    ax, ay = line_a.direction
    bx, by = line_b.direction
    denominator = ax * by - ay * bx
    if abs(denominator) < 1e-9:
        return None
    dx = line_b.point[0] - line_a.point[0]
    dy = line_b.point[1] - line_a.point[1]
    t = (dx * by - dy * bx) / denominator
    return (line_a.point[0] + t * ax, line_a.point[1] + t * ay)


def _oriented_away_from(line: LineFit, vertex: Point) -> LineFit:
    """Flip the direction so it points away from the apex."""
    dx = line.point[0] - vertex[0]
    dy = line.point[1] - vertex[1]
    if line.direction[0] * dx + line.direction[1] * dy < 0:
        return LineFit(
            point=line.point,
            direction=(-line.direction[0], -line.direction[1]),
            length=line.length,
        )
    return line


def included_angle_deg(line_a: LineFit, line_b: LineFit) -> float:
    """Angle between two direction vectors via ``atan2``, in degrees.

    Both directions must already point AWAY from the apex, so the value is the
    groove's included angle and not its supplement. ``atan2(|cross|, dot)`` is
    used rather than ``acos(dot)`` because it stays accurate for small angles.
    """
    ax, ay = line_a.direction
    bx, by = line_b.direction
    cross = abs(ax * by - ay * bx)
    dot = ax * bx + ay * by
    return math.degrees(math.atan2(cross, dot))


def _inside(point: Point, bounds: Optional[Rect]) -> bool:
    if bounds is None:
        return True
    x, y, w, h = bounds
    return x <= point[0] <= x + w and y <= point[1] <= y + h


def find_bevel_geometry(
    segments: np.ndarray,
    bounds: Optional[Rect] = None,
    min_separation_deg: float = MIN_ANGULAR_SEPARATION_DEG,
) -> Optional[BevelGeometry]:
    """Locate the two bevel faces, their apex, and the included angle.

    Returns ``None`` when fewer than two angularly-separated clusters exist or
    when the extrapolated lines do not converge inside ``bounds`` — the caller
    turns that into NO MEDIBLE "bevel vertex not visible".

    Cluster pair selection maximises ``min(length_a, length_b)``, with total
    length as tie-break. A V-groove's two bevel faces are the two longest
    MUTUALLY strong lines in the framed joint (a bevel face spans the plate
    thickness; a root face is a 1-2 mm land), whereas picking the two longest
    clusters outright can pair one long bevel with an unrelated short cluster.
    """
    segments = np.asarray(segments, dtype=np.float64).reshape(-1, 4)
    clusters = cluster_by_angular_separation(segments, min_separation_deg)
    if len(clusters) < 2:
        return None

    fits = [fit_line(segments[indices]) for indices in clusters]

    best: Optional[Tuple[float, float, LineFit, LineFit, Point]] = None
    for i in range(len(fits)):
        for j in range(i + 1, len(fits)):
            first, second = fits[i], fits[j]
            if (
                angular_distance(first.orientation_deg, second.orientation_deg)
                <= min_separation_deg
            ):
                continue
            vertex = intersect(first, second)
            if vertex is None or not _inside(vertex, bounds):
                continue
            score = (
                min(first.length, second.length),
                first.length + second.length,
            )
            if best is None or score > best[:2]:
                best = (score[0], score[1], first, second, vertex)

    if best is None:
        return None

    _, _, line_a, line_b, vertex = best
    line_a = _oriented_away_from(line_a, vertex)
    line_b = _oriented_away_from(line_b, vertex)
    return BevelGeometry(
        line_a=line_a,
        line_b=line_b,
        vertex=vertex,
        included_angle_deg=included_angle_deg(line_a, line_b),
    )
