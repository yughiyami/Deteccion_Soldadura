"""Root-face edge detection and root-gap measurement.

Spec: Requirements "Root-Face Edge Detection for Gap Measurement" and
"Acceptance Range — Root Gap".
Design: `Module B Pipeline` steps 9-10.

WHY THIS IS A SEPARATE STEP
---------------------------
The root gap is NOT the separation of the two bevel lines at their extrapolated
intersection. Those lines meet at a point, so that separation is identically
zero by construction for every joint. The physical root gap is the distance
between the two plate END FACES, which are a different pair of edges entirely.
This module finds them.

METHOD
------
1. Centre a search band on the bevel vertex (an angle/position reference only)
   with half-width ``N = max(K * margin_mm, N_MIN_PX)``. The pixel floor matters:
   at the 5 px/mm resolution limit ``1.5 mm`` is only 7.5 px, and a band that
   narrow fails joints that are perfectly measurable.
2. Run an independent Canny/Hough pass inside that band. The band is
   deliberately NOT confined to the joint ROI — it is a small, self-contained
   crop with its own Otsu threshold.
3. Keep only candidates that are **near-vertical** (default +/-15 deg of true
   vertical) AND **not collinear with either bevel-face line**. At shallow bevel
   angles the band overlaps the bevel faces, and a short noisy Hough fragment of
   a bevel face can measure near-vertical; a fragment whose BOTH endpoints lie
   on a bevel line is that fragment, so it is dropped.
4. If nothing valid is found, widen the band ONCE by x1.5 and retry. The single
   documented retry absorbs band-centre error from the vertex extrapolation.
   A second failure is NO MEDIBLE "root-face edges not found" — never RECHAZADO.
5. The gap is the HORIZONTAL distance between the two fitted root-face lines at
   the band's reference line (the horizontal scanline at the band's vertical
   midpoint), converted to millimetres with the per-image K.

LIMIT: because the band half-width is ``K * margin_mm``, a joint whose gap
exceeds ``2 * margin_mm * 1.5`` (the widened band) cannot be bracketed and is
reported unmeasurable rather than silently mis-measured.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from . import edges as edges_module
from .clustering import LineFit, fit_line

Point = Tuple[float, float]
Rect = Tuple[int, int, int, int]

#: Millimetre margin used to size the search band around the vertex.
DEFAULT_MARGIN_MM = 1.5
#: Documented pixel floor for the band half-width.
N_MIN_PX = 15
#: Maximum deviation from true vertical for a root-face candidate.
DEFAULT_VERTICAL_TOLERANCE_DEG = 15.0
#: Perpendicular tolerance for "this segment lies on that bevel line".
DEFAULT_COLLINEAR_TOLERANCE_PX = 2.5
#: The single permitted band widening factor.
WIDEN_FACTOR = 1.5
#: Hough parameters for the narrow band pass (much smaller scale than the ROI).
BAND_HOUGH_THRESHOLD = 10
BAND_MIN_LINE_LENGTH_RATIO = 0.30
BAND_MIN_LINE_LENGTH_PX = 6
BAND_MAX_LINE_GAP = 4
BAND_GAUSSIAN_KSIZE = 3


@dataclass(frozen=True)
class RootFaceResult:
    """The two root-face edges and the gap they define."""

    gap_px: float
    gap_mm: float
    left_line: LineFit
    right_line: LineFit
    #: The band actually used, ``(x, y, w, h)``.
    band: Rect
    #: Reference scanline: the band's vertical midpoint.
    reference_y: float
    #: ``True`` when the single x1.5 widening retry was needed.
    widened: bool


def band_half_width_px(
    k_px_mm: float,
    margin_mm: float = DEFAULT_MARGIN_MM,
    n_min_px: int = N_MIN_PX,
) -> float:
    """``N = max(K * margin_mm, N_min_px)``."""
    return float(max(float(k_px_mm) * float(margin_mm), float(n_min_px)))


def band_rect(vertex: Point, half_width: float, shape: Tuple[int, int]) -> Rect:
    """Square band of half-width ``N`` centred on the vertex, clipped to frame."""
    height, width = shape[:2]
    x0 = int(max(0, math.floor(vertex[0] - half_width)))
    y0 = int(max(0, math.floor(vertex[1] - half_width)))
    x1 = int(min(width, math.ceil(vertex[0] + half_width)))
    y1 = int(min(height, math.ceil(vertex[1] + half_width)))
    return (x0, y0, max(0, x1 - x0), max(0, y1 - y0))


def reference_line_y(band: Rect) -> float:
    """The band's reference line: the scanline at its vertical midpoint."""
    _, y, _, h = band
    return float(y) + float(h) / 2.0


def is_near_vertical(
    segment: Sequence[float],
    tolerance_deg: float = DEFAULT_VERTICAL_TOLERANCE_DEG,
) -> bool:
    """``True`` when the segment is within ``tolerance_deg`` of true vertical."""
    x1, y1, x2, y2 = segment
    angle = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0
    return abs(angle - 90.0) <= float(tolerance_deg)


def is_collinear_with_line(
    segment: Sequence[float],
    line: LineFit,
    tolerance_px: float = DEFAULT_COLLINEAR_TOLERANCE_PX,
) -> bool:
    """``True`` when the WHOLE segment lies on ``line``.

    Both endpoints must be within tolerance. Requiring both is what keeps a
    genuine root face — whose top endpoint touches the bevel line at the
    bevel/root junction — from being discarded.
    """
    dx, dy = line.direction
    for px, py in ((segment[0], segment[1]), (segment[2], segment[3])):
        offset_x = float(px) - line.point[0]
        offset_y = float(py) - line.point[1]
        if abs(offset_x * dy - offset_y * dx) > float(tolerance_px):
            return False
    return True


def _x_at(line: LineFit, y: float) -> Optional[float]:
    """x where ``line`` crosses the horizontal scanline ``y``."""
    dx, dy = line.direction
    if abs(dy) < 1e-9:
        return None
    t = (float(y) - line.point[1]) / dy
    return line.point[0] + t * dx


def _band_segments(image: np.ndarray, band: Rect) -> np.ndarray:
    x, y, w, h = band
    if w < 3 or h < 3:
        return np.empty((0, 4), dtype=np.float64)
    gray = edges_module.to_blurred_gray(
        np.asarray(image)[y : y + h, x : x + w], BAND_GAUSSIAN_KSIZE
    )
    segments = edges_module.hough_segments(
        edges_module.canny(gray),
        min_line_length=max(BAND_MIN_LINE_LENGTH_PX, BAND_MIN_LINE_LENGTH_RATIO * h),
        hough_threshold=BAND_HOUGH_THRESHOLD,
        max_line_gap=BAND_MAX_LINE_GAP,
    )
    if len(segments):
        segments[:, [0, 2]] += x
        segments[:, [1, 3]] += y
    return segments


def _candidates(
    segments: np.ndarray,
    bevel_lines: Sequence[LineFit],
    vertical_tolerance_deg: float,
    collinear_tolerance_px: float,
) -> np.ndarray:
    keep: List[np.ndarray] = []
    for segment in segments:
        if not is_near_vertical(segment, vertical_tolerance_deg):
            continue
        if any(
            is_collinear_with_line(segment, line, collinear_tolerance_px)
            for line in bevel_lines
        ):
            continue
        keep.append(segment)
    return np.array(keep, dtype=np.float64) if keep else np.empty((0, 4))


def _measure(
    image: np.ndarray,
    band: Rect,
    vertex: Point,
    bevel_lines: Sequence[LineFit],
    k_px_mm: float,
    vertical_tolerance_deg: float,
    collinear_tolerance_px: float,
    widened: bool,
) -> Optional[RootFaceResult]:
    candidates = _candidates(
        _band_segments(image, band),
        bevel_lines,
        vertical_tolerance_deg,
        collinear_tolerance_px,
    )
    if len(candidates) < 2:
        return None

    midpoints_x = (candidates[:, 0] + candidates[:, 2]) / 2.0
    left = candidates[midpoints_x < vertex[0]]
    right = candidates[midpoints_x > vertex[0]]
    if len(left) == 0 or len(right) == 0:
        return None

    reference_y = reference_line_y(band)
    left_line = fit_line(left)
    right_line = fit_line(right)
    left_x = _x_at(left_line, reference_y)
    right_x = _x_at(right_line, reference_y)
    if left_x is None or right_x is None:
        return None

    gap_px = abs(right_x - left_x)
    return RootFaceResult(
        gap_px=gap_px,
        gap_mm=gap_px / float(k_px_mm),
        left_line=left_line,
        right_line=right_line,
        band=band,
        reference_y=reference_y,
        widened=widened,
    )


def detect_root_faces(
    image: np.ndarray,
    geometry,
    k_px_mm: float,
    *,
    margin_mm: float = DEFAULT_MARGIN_MM,
    n_min_px: int = N_MIN_PX,
    vertical_tolerance_deg: float = DEFAULT_VERTICAL_TOLERANCE_DEG,
    collinear_tolerance_px: float = DEFAULT_COLLINEAR_TOLERANCE_PX,
) -> Optional[RootFaceResult]:
    """Find the two root-face edges and the gap between them.

    ``geometry`` is a :class:`~modules.vgroove.clustering.BevelGeometry`; only
    its vertex (band centre) and its two bevel lines (collinearity exclusion)
    are used. Returns ``None`` after the single x1.5 widening retry fails.
    """
    bevel_lines = (geometry.line_a, geometry.line_b)
    half_width = band_half_width_px(k_px_mm, margin_mm, n_min_px)

    for widened, factor in ((False, 1.0), (True, WIDEN_FACTOR)):
        result = _measure(
            image,
            band_rect(geometry.vertex, half_width * factor, np.asarray(image).shape[:2]),
            geometry.vertex,
            bevel_lines,
            k_px_mm,
            vertical_tolerance_deg,
            collinear_tolerance_px,
            widened,
        )
        if result is not None:
            return result
    return None
