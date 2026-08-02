"""Synthetic fixtures for Module B (V-groove metrology) unit tests.

Every frame is drawn programmatically from real plate polygons (``cv2.fillPoly``
on a 2x supersampled canvas, then ``INTER_AREA`` downscale for sub-pixel edge
placement), so the tests have *known ground truth*: exact included angle, exact
root gap in millimetres, and a real ``cv2.aruco`` marker of known side length
that fixes the calibration factor K.

Rendered geometry (end view of a Single-V butt joint, camera looking along the
weld seam)::

        \\                                   /
         \\   left bevel      right bevel  /
          \\                             /
           |<-- root gap -->|              <- root faces (near-vertical)
           |                |
           |                |

Only the four load-bearing edges are inside the frame: the two bevel faces and
the two root faces. The plate top and bottom silhouettes are drawn far outside
the canvas on purpose — the capture-time bounding box (design.md, Module B
Pipeline step 4) is exactly the operator guide that frames the joint this way,
and keeping the silhouettes out of frame mirrors that contract instead of
testing against a framing the module never promises to handle.

The ArUco marker sits in the top-left corner, on the left plate but OUTSIDE the
capture bounding box, so it cannot pollute the ROI-scoped Otsu threshold.

Rotated variants rotate the plate polygons about the bevel vertex, which is what
proves the angular-separation clustering is genuinely rotation-agnostic: at
``rotation_deg=35`` both bevel lines share the same slope sign, so the discarded
slope-sign clustering would collapse them into one cluster.
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

import cv2
import numpy as np

# --- Frame geometry -------------------------------------------------------

FRAME_H = 440
FRAME_W = 560

ARUCO_DICT_ID = cv2.aruco.DICT_4X4_50
MARKER_ID = 7
#: Real-world side length of the printed reference marker.
MARKER_SIDE_MM = 10.0
#: Rendered marker side; 80 px / 10 mm -> K = 8 px/mm, comfortably above the
#: 5 px/mm minimum-resolution floor.
MARKER_SIDE_PX = 80
#: Offset from the frame border. ``cv2.aruco`` rejects candidate quads that sit
#: flush against the image edge, so the marker keeps a real margin.
MARKER_ORIGIN = (30, 30)
#: White quiet zone painted around the marker so it stays detectable on plate.
MARKER_QUIET_ZONE_PX = 30

#: Calibration factor implied by the default marker rendering.
GEOMETRY_K_PX_MM = MARKER_SIDE_PX / MARKER_SIDE_MM

#: x of the extrapolated bevel vertex (the joint centreline) before rotation.
VERTEX_X = 300.0
#: y where the bevel faces stop and the root faces begin, before rotation.
ROOT_TOP_Y = 240.0

#: Capture-time bounding box (x, y, w, h) framing the joint. Excludes the ArUco
#: marker; includes the whole bevel run and the top of the root faces.
ROI_BBOX = (155, 60, 305, 215)

PLATE_BGR = (150, 148, 146)
BACKGROUND_BGR = (38, 40, 44)
NOISE_SIGMA = 3.0

#: Supersampling factor used while drawing the polygons.
_SS = 2
#: Polygon extent well outside the canvas, so no plate silhouette is visible.
_BIG = 4000.0
#: Length of the drawn bevel faces; long enough to leave the frame.
_BEVEL_LEN = 1600.0


def vertex_y(included_angle_deg: float, root_gap_mm: float) -> float:
    """y of the extrapolated bevel vertex (angle reference only, never the gap).

    The two bevel lines meet ``(gap/2) / tan(included/2)`` pixels BELOW the top
    of the root faces — which is precisely why the vertex converges to a zero
    gap and must not be used to measure one.
    """
    half = math.radians(included_angle_deg / 2.0)
    gap_px = root_gap_mm * GEOMETRY_K_PX_MM
    return ROOT_TOP_Y + (gap_px / 2.0) / math.tan(half)


def vertex_xy(
    included_angle_deg: float = 60.0, root_gap_mm: float = 2.5
) -> Tuple[float, float]:
    return (VERTEX_X, vertex_y(included_angle_deg, root_gap_mm))


def _rotate(points: np.ndarray, degrees: float, centre: Tuple[float, float]) -> np.ndarray:
    if not degrees:
        return points
    theta = math.radians(degrees)
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    rotation = np.array([[cos_t, -sin_t], [sin_t, cos_t]], dtype=np.float64)
    origin = np.asarray(centre, dtype=np.float64)
    return (points - origin) @ rotation.T + origin


def _plate_polygons(
    included_angle_deg: float, root_gap_mm: float
) -> Tuple[np.ndarray, np.ndarray]:
    """Left and right plate outlines, unrotated, in float image coordinates."""
    half = math.radians(included_angle_deg / 2.0)
    gap_px = root_gap_mm * GEOMETRY_K_PX_MM
    left_x = VERTEX_X - gap_px / 2.0
    right_x = VERTEX_X + gap_px / 2.0

    dx = _BEVEL_LEN * math.sin(half)
    dy = _BEVEL_LEN * math.cos(half)

    left = np.array(
        [
            [left_x - dx, ROOT_TOP_Y - dy],  # far end of the bevel face
            [left_x, ROOT_TOP_Y],  # bevel -> root face junction
            [left_x, _BIG],  # root face running off frame
            [-_BIG, _BIG],
            [-_BIG, -_BIG],
        ],
        dtype=np.float64,
    )
    right = np.array(
        [
            [right_x + dx, ROOT_TOP_Y - dy],
            [right_x, ROOT_TOP_Y],
            [right_x, _BIG],
            [_BIG, _BIG],
            [_BIG, -_BIG],
        ],
        dtype=np.float64,
    )
    return left, right


def _draw_marker(canvas: np.ndarray, side_px: int, origin=MARKER_ORIGIN) -> None:
    dictionary = cv2.aruco.getPredefinedDictionary(ARUCO_DICT_ID)
    marker = cv2.aruco.generateImageMarker(dictionary, MARKER_ID, side_px)
    x, y = origin
    # A quiet zone is mandatory for detection; the marker is pasted onto a white
    # pad so it stays detectable against the mid-grey plate.
    pad = MARKER_QUIET_ZONE_PX
    canvas[y - pad : y + side_px + pad, x - pad : x + side_px + pad] = 255
    canvas[y : y + side_px, x : x + side_px] = marker[:, :, None]


def render_vgroove(
    *,
    included_angle_deg: float = 60.0,
    root_gap_mm: float = 2.5,
    rotation_deg: float = 0.0,
    with_marker: bool = True,
    marker_side_px: int = MARKER_SIDE_PX,
    noise_sigma: float = NOISE_SIGMA,
    texture: bool = True,
    blur_ksize: int = 0,
    seed: int = 0,
) -> np.ndarray:
    """Render an 8-bit BGR V-groove capture with known angle and root gap.

    ``marker_side_px`` is independent of the drawn geometry: shrinking it lowers
    the calibration K without redrawing the joint, which is how the
    insufficient-resolution fixture is built (the gate fires before any geometry
    is attempted, so the disagreement is never observed).
    """
    rng = np.random.default_rng(seed)
    centre = vertex_xy(included_angle_deg, root_gap_mm)

    big = np.empty((FRAME_H * _SS, FRAME_W * _SS, 3), dtype=np.uint8)
    big[:] = np.asarray(BACKGROUND_BGR, dtype=np.uint8)
    for polygon in _plate_polygons(included_angle_deg, root_gap_mm):
        rotated = _rotate(polygon, rotation_deg, centre) * _SS
        cv2.fillPoly(big, [np.round(rotated).astype(np.int32)], PLATE_BGR)

    frame = cv2.resize(big, (FRAME_W, FRAME_H), interpolation=cv2.INTER_AREA).astype(
        np.float32
    )

    if texture:
        # Low-frequency mottling: a realistic, weakly bimodal intensity
        # histogram, per the Testing Strategy note on Otsu-on-intensity.
        coarse = rng.normal(0.0, 9.0, (FRAME_H // 16 + 1, FRAME_W // 16 + 1, 1))
        frame += cv2.resize(
            coarse.astype(np.float32), (FRAME_W, FRAME_H), interpolation=cv2.INTER_CUBIC
        )[:, :, None]
    if noise_sigma:
        frame += rng.normal(0.0, noise_sigma, frame.shape).astype(np.float32)

    frame = np.clip(frame, 0, 255).astype(np.uint8)
    if with_marker:
        _draw_marker(frame, marker_side_px)
    if blur_ksize:
        frame = cv2.GaussianBlur(frame, (blur_ksize, blur_ksize), 0)
    return frame


# --- Named fixtures -------------------------------------------------------


def roi_bbox() -> Tuple[int, int, int, int]:
    """The required capture-time bounding box for the rendered joints."""
    return ROI_BBOX


def in_range_capture(*, seed: int = 0) -> np.ndarray:
    """Angle 60 deg and gap 2.5 mm — both inside the AWS D1.1 ranges."""
    return render_vgroove(included_angle_deg=60.0, root_gap_mm=2.5, seed=seed)


def angle_out_of_range_capture(*, seed: int = 1) -> np.ndarray:
    """Angle 70 deg (out of 55-65) with an in-range gap."""
    return render_vgroove(included_angle_deg=70.0, root_gap_mm=2.5, seed=seed)


def gap_out_of_range_capture(*, seed: int = 2) -> np.ndarray:
    """Gap 3.5 mm (out of 2.0-3.0) with an in-range angle."""
    return render_vgroove(included_angle_deg=60.0, root_gap_mm=3.5, seed=seed)


def rotated_capture(*, rotation_deg: float = 35.0, seed: int = 3) -> np.ndarray:
    """In-frame rotated joint.

    At 35 deg both bevel orientations land in the same slope-sign half, so
    slope-sign clustering merges them; angular-separation clustering does not.
    """
    return render_vgroove(
        included_angle_deg=60.0, root_gap_mm=2.5, rotation_deg=rotation_deg, seed=seed
    )


def shallow_bevel_capture(*, seed: int = 4) -> np.ndarray:
    """Shallow bevel (57 deg, near the bottom of the range) with a 1.2 mm gap.

    The vertex sits only ~9 px below the root-face tops, so the root-face search
    band overlaps the bevel faces — the case the collinearity exclusion exists
    for. The gap is deliberately out of range so the case also proves a
    RECHAZADO verdict still carries a real measurement.

    57 rather than 55: at exactly 55 the measured angle straddles the inclusive
    acceptance boundary, which makes the fired-rule list depend on sub-degree
    Hough noise instead of on the behaviour under test.
    """
    return render_vgroove(included_angle_deg=57.0, root_gap_mm=1.2, seed=seed)


def wide_gap_capture(*, seed: int = 10) -> np.ndarray:
    """Gap 4.0 mm: the root faces fall just OUTSIDE the initial search band.

    Half the gap is 16 px while ``N = max(K * 1.5 mm, 15 px) = 15 px``, so the
    first pass finds nothing and only the single x1.5 widening retry succeeds.
    """
    return render_vgroove(included_angle_deg=60.0, root_gap_mm=4.0, seed=seed)


def blurry_capture(*, seed: int = 5) -> np.ndarray:
    return render_vgroove(blur_ksize=31, seed=seed)


def capture_without_marker(*, seed: int = 6) -> np.ndarray:
    return render_vgroove(with_marker=False, seed=seed)


def low_resolution_capture(*, seed: int = 7) -> np.ndarray:
    """Marker rendered at 30 px for a 10 mm side -> K = 3 px/mm (< 5)."""
    return render_vgroove(marker_side_px=30, seed=seed)


def single_bevel_capture(
    *, included_angle_deg: float = 60.0, seed: int = 8
) -> np.ndarray:
    """A single straight bevel face and nothing else.

    One orientation cluster only, so no vertex can be extrapolated. Rendered as
    a half-plane rather than by erasing part of a full joint: erasing would
    leave a paint boundary that Hough reads as a second, spurious cluster.
    """
    rng = np.random.default_rng(seed)
    half = math.radians(included_angle_deg / 2.0)
    direction = np.array([math.sin(half), math.cos(half)], dtype=np.float64)
    anchor = np.array([VERTEX_X, ROOT_TOP_Y], dtype=np.float64)
    polygon = np.array(
        [
            anchor - 3000.0 * direction,
            anchor + 3000.0 * direction,
            [-_BIG, _BIG],
            [-_BIG, -_BIG],
        ],
        dtype=np.float64,
    )

    big = np.empty((FRAME_H * _SS, FRAME_W * _SS, 3), dtype=np.uint8)
    big[:] = np.asarray(BACKGROUND_BGR, dtype=np.uint8)
    cv2.fillPoly(big, [np.round(polygon * _SS).astype(np.int32)], PLATE_BGR)
    frame = cv2.resize(big, (FRAME_W, FRAME_H), interpolation=cv2.INTER_AREA).astype(
        np.float32
    )
    frame += rng.normal(0.0, NOISE_SIGMA, frame.shape).astype(np.float32)
    frame = np.clip(frame, 0, 255).astype(np.uint8)
    _draw_marker(frame, MARKER_SIDE_PX)
    return frame


def no_root_face_capture(*, seed: int = 9) -> np.ndarray:
    """Both bevels intact, but the root-face band is wiped flat."""
    frame = render_vgroove(seed=seed)
    vx, vy = vertex_xy()
    half = 40
    frame[
        int(vy) - half : int(vy) + half, int(vx) - half : int(vx) + half
    ] = np.asarray(PLATE_BGR, dtype=np.uint8)
    return frame


def expected_k_px_mm(marker_side_px: int = MARKER_SIDE_PX) -> float:
    return marker_side_px / MARKER_SIDE_MM


def gap_mm_to_px(root_gap_mm: float) -> float:
    return root_gap_mm * GEOMETRY_K_PX_MM


def marker_free_gray(shape: Optional[Tuple[int, int]] = None) -> np.ndarray:
    """Flat grey frame with no marker and no geometry (calibration RED case)."""
    height, width = shape or (FRAME_H, FRAME_W)
    return np.full((height, width, 3), 120, dtype=np.uint8)
