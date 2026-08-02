"""Tunable configuration for Module B. Every default comes from the design/ADRs.

Keeping the thresholds in one frozen dataclass mirrors Module A's
``InspectionConfig`` and gives Slice 3a a single object to expose per request.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import calibration, edges, quality, root_face, rules

#: The only bevel geometry this capability supports (spec: "Single-V Scope").
SUPPORTED_BEVEL_TYPE = "single-v"


@dataclass(frozen=True)
class VGrooveConfig:
    """Thresholds for the whole Module B pipeline."""

    # Step 1 — blur gate
    blur_threshold: float = quality.DEFAULT_BLUR_THRESHOLD
    # Steps 2-3 — calibration and resolution gate
    marker_side_mm: float = calibration.DEFAULT_MARKER_SIDE_MM
    aruco_dictionary_id: int = calibration.DEFAULT_ARUCO_DICT_ID
    minimum_k_px_mm: float = calibration.MINIMUM_K_PX_MM
    # Steps 4-5 — ROI edge extraction
    gaussian_ksize: int = edges.DEFAULT_GAUSSIAN_KSIZE
    hough_threshold: int = edges.DEFAULT_HOUGH_THRESHOLD
    min_line_length_ratio: float = edges.DEFAULT_MIN_LINE_LENGTH_RATIO
    max_line_gap: int = edges.DEFAULT_MAX_LINE_GAP
    # Steps 6-8 — clustering (angular separation ONLY, never slope sign)
    min_angular_separation_deg: float = 20.0
    # Steps 9-10 — root-face band
    margin_mm: float = root_face.DEFAULT_MARGIN_MM
    n_min_px: int = root_face.N_MIN_PX
    vertical_tolerance_deg: float = root_face.DEFAULT_VERTICAL_TOLERANCE_DEG
    collinear_tolerance_px: float = root_face.DEFAULT_COLLINEAR_TOLERANCE_PX
    # Step 12 — AWS D1.1 acceptance ranges
    angle_min_deg: float = rules.ANGLE_MIN_DEG
    angle_max_deg: float = rules.ANGLE_MAX_DEG
    gap_min_mm: float = rules.GAP_MIN_MM
    gap_max_mm: float = rules.GAP_MAX_MM


DEFAULT_CONFIG = VGrooveConfig()
