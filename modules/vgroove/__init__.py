"""Module B — pre-weld Single-V groove metrology (classical CV, no ML).

Public API::

    from modules.vgroove import inspect
    result = inspect(capture_bgr, bbox)          # bbox = (x, y, w, h)

Everything in this package is a **pure function of its inputs**: no filesystem,
no database, no network. Persistence (Slice 2) and HTTP (Slice 3a) live above it.

Pipeline (design.md, "Module B Pipeline"):

1. Blur gate — variance of the Laplacian.
2. ArUco detection -> K (px/mm) from the marker's known side length.
3. Resolution gate — ``K < 5 px/mm`` stops before any geometry is attempted.
4. ROI crop from the REQUIRED capture-time bounding box (the sole ROI source;
   automatic coarse detection is out of scope for this capability).
5. Greyscale -> Gaussian -> Canny (Otsu-derived, ROI-scoped) -> HoughLinesP.
6. Clustering by ANGULAR SEPARATION (> 20 deg), rotation-agnostic. Slope-sign
   clustering is forbidden: a rotated joint can put both bevels in the same
   slope-sign half and produce a false "bevel vertex not visible".
7. Bevel-vertex extrapolation — an ANGLE/POSITION REFERENCE ONLY. Both bevel
   lines pass through it, so the separation there is identically zero; it can
   never be the root gap.
8. Included angle via ``atan2`` on the two fitted direction vectors.
9. Root-face edge detection in a bounded band around the vertex
   (``N = max(K * margin_mm, 15 px)``), near-vertical +/-15 deg, excluding
   segments collinear with either bevel line, one x1.5 widening retry.
10. Root gap = horizontal distance between the two root-face edges at the band's
    reference line (the scanline at the band's vertical midpoint), / K.
11. Five-branch NO MEDIBLE decision tree.
12. ``angle in [55, 65]`` and ``gap in [2.0, 3.0]`` (AWS D1.1) or RECHAZADO.

RECHAZADO (measured, out of tolerance) and NO MEDIBLE (not measurable) are never
conflated — see :mod:`modules.vgroove.result`.

Assumptions & Limits (design.md, "Assumptions & Limits") — these bound the
validity of every verdict this module returns:

* **Perpendicular camera.** Oblique views bias angle and gap; not corrected.
* **Passive 2D metrology**, not laser triangulation; depth effects unmodeled.
* **Minimum resolution >= 5 px/mm**, derived generically from the +/-0.5 mm
  measurement tolerance.
* **ArUco marker coplanarity.** The marker must lie in the joint's plane and as
  close as practical to the ROI, otherwise K is invalid at the measurement
  location.
* **Modest in-frame rotation.** Clustering and the included angle are fully
  rotation-agnostic, but the root faces must be near-vertical (+/-15 deg by
  default), so a strongly rotated capture is reported NO MEDIBLE "root-face
  edges not found" rather than mis-measured.
* **Gap bracketing.** The search band is sized from ``margin_mm``; a gap wider
  than the widened band cannot be bracketed and is reported unmeasurable.
* **`cv2.aruco` requires `opencv-contrib-python`.** The `api` image must remove
  the bare and headless OpenCV variants after install (see design.md,
  "Dependencies: OpenCV package conflict"); host-run unit tests are not
  protected by that fix.
"""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np

from . import calibration, clustering, edges, quality, root_face, rules
from .calibration import CalibrationResult
from .clustering import BevelGeometry, LineFit
from .config import DEFAULT_CONFIG, SUPPORTED_BEVEL_TYPE, VGrooveConfig
from .result import (
    CAUSE_BEVEL_VERTEX_NOT_VISIBLE,
    CAUSE_IMAGE_BLURRY,
    CAUSE_INSUFFICIENT_RESOLUTION,
    CAUSE_REFERENCE_OBJECT_NOT_FOUND,
    CAUSE_ROOT_FACE_EDGES_NOT_FOUND,
    NO_MEDIBLE_CAUSES,
    UnsupportedBevelTypeError,
    VGrooveResult,
    Verdict,
    measured,
    no_medible,
)
from .root_face import RootFaceResult

Rect = Tuple[int, int, int, int]

__all__ = [
    "inspect",
    "VGrooveResult",
    "Verdict",
    "VGrooveConfig",
    "DEFAULT_CONFIG",
    "UnsupportedBevelTypeError",
    "SUPPORTED_BEVEL_TYPE",
    "BevelGeometry",
    "LineFit",
    "CalibrationResult",
    "RootFaceResult",
    "NO_MEDIBLE_CAUSES",
    "CAUSE_IMAGE_BLURRY",
    "CAUSE_REFERENCE_OBJECT_NOT_FOUND",
    "CAUSE_INSUFFICIENT_RESOLUTION",
    "CAUSE_BEVEL_VERTEX_NOT_VISIBLE",
    "CAUSE_ROOT_FACE_EDGES_NOT_FOUND",
]


def inspect(
    capture: np.ndarray,
    bbox: Optional[Rect],
    config: VGrooveConfig = DEFAULT_CONFIG,
    *,
    bevel_type: str = SUPPORTED_BEVEL_TYPE,
) -> VGrooveResult:
    """Measure a Single-V joint from one capture.

    ``capture`` is an 8-bit BGR image. ``bbox`` is the REQUIRED capture-time
    bounding box ``(x, y, w, h)`` framing the joint.

    Returns a :class:`VGrooveResult`. An unmeasurable capture is reported as
    NO MEDIBLE with a differentiated cause, never as an exception and never as
    RECHAZADO. Only two conditions raise, and neither is a measurement outcome:
    an unsupported bevel type and a missing/invalid bounding box.
    """
    if bevel_type != SUPPORTED_BEVEL_TYPE:
        raise UnsupportedBevelTypeError(
            f"bevel type {bevel_type!r} is not supported; this capability "
            f"measures {SUPPORTED_BEVEL_TYPE!r} geometry only"
        )
    # Fails fast on a missing box before any CV work; the box is the sole ROI
    # source, so there is nothing sensible to fall back to.
    edges.crop(capture, bbox)

    # --- Branch 1: blurry --------------------------------------------------
    if not quality.is_sharp(capture, config.blur_threshold):
        return no_medible(CAUSE_IMAGE_BLURRY)

    # --- Branch 2: no reference object ------------------------------------
    calibrated = calibration.calibrate(
        capture,
        marker_side_mm=config.marker_side_mm,
        dictionary_id=config.aruco_dictionary_id,
    )
    if not calibrated.found:
        return no_medible(CAUSE_REFERENCE_OBJECT_NOT_FOUND)
    k_px_mm = calibrated.k_px_mm

    # --- Branch 3: insufficient resolution --------------------------------
    if not calibration.meets_minimum_resolution(k_px_mm, config.minimum_k_px_mm):
        return no_medible(CAUSE_INSUFFICIENT_RESOLUTION, k_px_mm)

    segments = edges.extract_segments(
        capture,
        bbox,
        gaussian_ksize=config.gaussian_ksize,
        hough_threshold=config.hough_threshold,
        min_line_length_ratio=config.min_line_length_ratio,
        max_line_gap=config.max_line_gap,
    )

    # --- Branch 4: bevel vertex not visible -------------------------------
    geometry = clustering.find_bevel_geometry(
        segments, bbox, config.min_angular_separation_deg
    )
    if geometry is None:
        return no_medible(CAUSE_BEVEL_VERTEX_NOT_VISIBLE, k_px_mm)

    # --- Branch 5: root-face edges not found ------------------------------
    # Measured from a DISTINCT pair of edges; the vertex above is only the band
    # centre and the angle apex.
    root = root_face.detect_root_faces(
        capture,
        geometry,
        k_px_mm,
        margin_mm=config.margin_mm,
        n_min_px=config.n_min_px,
        vertical_tolerance_deg=config.vertical_tolerance_deg,
        collinear_tolerance_px=config.collinear_tolerance_px,
    )
    if root is None:
        return no_medible(CAUSE_ROOT_FACE_EDGES_NOT_FOUND, k_px_mm)

    fired = rules.evaluate(
        geometry.included_angle_deg,
        root.gap_mm,
        angle_min_deg=config.angle_min_deg,
        angle_max_deg=config.angle_max_deg,
        gap_min_mm=config.gap_min_mm,
        gap_max_mm=config.gap_max_mm,
    )
    return measured(fired, geometry.included_angle_deg, root.gap_mm, k_px_mm)
