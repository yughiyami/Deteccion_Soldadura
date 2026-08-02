"""Module A — pre-weld surface contamination inspection (classical CV, no ML).

Public API::

    from modules.contaminant import inspect, create_golden_pattern
    result = inspect(capture_bgr, golden_pattern)

Everything in this package is a **pure function of its inputs**: no filesystem,
no database, no network. Persistence (Slice 2) and HTTP (Slice 3a) live above it.

Pipeline (design.md, "Module A Pipeline"):

1. Pattern & alignment gate — ArUco homography, re-projection tolerance 2.0 px.
2. BGR -> CIELAB (true CIE units).
3. Specular mask: ``L >= 245`` (8-bit scale) AND low chroma; excluded from all
   statistics and from every area denominator.
4. Minimum-valid-area gate: ``valid_area < 0.50 * ROI_area`` -> NO MEDIBLE.
5. Illumination normalization: global L-shift only (no CLAHE, no a/b change).
6. Reference statistics read from the pattern record (never recomputed).
7. Per-pixel scalar ΔE2000 vs ``pattern_mean_lab``; deviant iff
   ``ΔE2000 >= k * sigma_delta_e`` with k = 2.5 by default.
8. Morphology: ``MORPH_OPEN`` 3x3 then ``MORPH_CLOSE`` 5x5.
9. Rule evaluation with attribution: global 2.0% and critical sub-zone 0.5%;
   both may fire and both are reported.
10. Four-branch NO MEDIBLE decision tree.

Assumptions & Limits (design.md, "Assumptions & Limits") — these bound the
validity of every verdict this module returns:

* **Perpendicular camera.** Oblique views bias the measurement; not corrected.
* **Passive 2D imaging**, not laser triangulation; depth effects unmodeled.
* **Diffuse, low-specular lighting.** Per-lote golden patterns plus L-shift
  normalization mitigate drift but do not eliminate it.
* **Constant illuminant chromaticity.** Normalization shifts only L. No white
  balance or chromatic adaptation is applied, so a/b drift caused by a change
  of light source (LED vs fluorescent) is UNCORRECTED and will show up as
  contamination. Golden-pattern and production captures must use the same
  fixture. Future work: gray-card / reference-patch a/b correction.
* **ArUco marker coplanarity.** The marker must lie in the joint's plane and as
  close as practical to the ROI, otherwise the homography does not describe the
  measured surface.
* **`cv2.aruco` requires `opencv-contrib-python`.** The `api` image must remove
  the bare and headless OpenCV variants after install (see design.md,
  "Dependencies: OpenCV package conflict"); host-run unit tests are not
  protected by that fix.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from . import alignment as alignment_module
from . import color, delta_e, morphology, rules
from .alignment import (
    FAILURE_MARKER_NOT_FOUND_IN_CAPTURE,
    FAILURE_MARKER_NOT_FOUND_IN_REFERENCE,
    FAILURE_TOLERANCE_EXCEEDED,
    AlignmentResult,
)
from .delta_e import DEFAULT_K, delta_e_2000
from .pattern import (
    DEFAULT_CONFIG,
    GoldenPattern,
    InspectionConfig,
    PatternCaptureError,
    create_golden_pattern,
    rect_mask,
)
from .result import (
    CAUSE_ALIGNMENT_TOLERANCE_EXCEEDED,
    CAUSE_INSUFFICIENT_VALID_AREA,
    CAUSE_MARKER_NOT_FOUND_IN_CAPTURE,
    CAUSE_PATTERN_NOT_SELECTED,
    NO_MEDIBLE_CAUSES,
    ContaminantResult,
    Verdict,
    no_medible,
)
from .signature import PatternSignature, compute_signature

__all__ = [
    "inspect",
    "ContaminantResult",
    "Verdict",
    "GoldenPattern",
    "InspectionConfig",
    "PatternSignature",
    "PatternCaptureError",
    "create_golden_pattern",
    "compute_signature",
    "delta_e_2000",
    "DEFAULT_K",
    "DEFAULT_CONFIG",
    "NO_MEDIBLE_CAUSES",
    "CAUSE_PATTERN_NOT_SELECTED",
    "CAUSE_MARKER_NOT_FOUND_IN_CAPTURE",
    "CAUSE_ALIGNMENT_TOLERANCE_EXCEEDED",
    "CAUSE_INSUFFICIENT_VALID_AREA",
]

#: Alignment failures mapped onto the production NO MEDIBLE causes. A reference
#: image without a marker cannot reach production (patterns are rejected at
#: capture time), but if a legacy record slips through it is reported as a
#: capture-side marker failure rather than crashing the inspection.
_ALIGNMENT_CAUSES = {
    FAILURE_MARKER_NOT_FOUND_IN_CAPTURE: CAUSE_MARKER_NOT_FOUND_IN_CAPTURE,
    FAILURE_MARKER_NOT_FOUND_IN_REFERENCE: CAUSE_MARKER_NOT_FOUND_IN_CAPTURE,
    FAILURE_TOLERANCE_EXCEEDED: CAUSE_ALIGNMENT_TOLERANCE_EXCEEDED,
}


def inspect(
    capture: np.ndarray,
    pattern: Optional[GoldenPattern],
    config: InspectionConfig = DEFAULT_CONFIG,
) -> ContaminantResult:
    """Inspect a production capture against a golden pattern.

    ``capture`` is an 8-bit BGR image. ``pattern`` is the selected
    :class:`GoldenPattern`, or ``None`` when the operator selected none.
    Returns a :class:`ContaminantResult`; never raises for an unmeasurable
    capture — those are reported as NO MEDIBLE with a differentiated cause.
    """
    # --- Decision-tree branch 1: no pattern selected ----------------------
    if pattern is None:
        return no_medible(CAUSE_PATTERN_NOT_SELECTED)

    # --- Decision-tree branches 2 and 3: alignment gate -------------------
    registration: AlignmentResult = alignment_module.align(
        capture,
        pattern.reference_image,
        tolerance_px=config.alignment_tolerance_px,
        dictionary_id=config.aruco_dictionary_id,
    )
    if not registration.aligned:
        return no_medible(_ALIGNMENT_CAUSES[registration.failure])

    warped = registration.warped
    lab = color.to_lab(warped)

    roi = rect_mask(warped.shape[:2], pattern.roi)
    specular = color.specular_mask(
        lab, l_min=config.specular_l_min, chroma_max=config.specular_chroma_max
    )
    # Pixels outside the warped capture's footprint carry no data at all, so
    # they are excluded alongside specular pixels.
    valid = roi & registration.coverage & ~specular

    roi_area = int(roi.sum())
    valid_area = int(valid.sum())

    # --- Decision-tree branch 4: insufficient valid area ------------------
    if not rules.has_sufficient_valid_area(
        valid_area, roi_area, config.min_valid_area_ratio
    ):
        return no_medible(CAUSE_INSUFFICIENT_VALID_AREA)

    normalized = color.illumination_normalize(
        lab,
        pattern_mean_l=pattern.signature.pattern_mean_lab[0],
        valid_mask=valid,
    )

    # sigma_delta_e comes from the pattern record — capture-time fixed.
    deviant = delta_e.deviant_mask(
        normalized,
        pattern.signature.pattern_mean_lab,
        sigma_delta_e=pattern.signature.sigma_delta_e,
        k=config.k,
    )
    deviant = morphology.clean_mask(deviant & valid) & valid

    global_area_pct = rules.area_pct(int(deviant.sum()), valid_area)

    critical_area_pct = None
    if pattern.critical_zone is not None:
        critical = valid & rect_mask(warped.shape[:2], pattern.critical_zone)
        critical_area_pct = rules.area_pct(
            int((deviant & critical).sum()), int(critical.sum())
        )

    fired = rules.evaluate(
        global_area_pct,
        critical_area_pct,
        global_threshold_pct=config.global_threshold_pct,
        critical_threshold_pct=config.critical_threshold_pct,
    )

    return ContaminantResult(
        verdict=Verdict.RECHAZADO if fired else Verdict.APROBADO,
        cause=None,
        fired_rules=fired,
        global_area_pct=global_area_pct,
        critical_area_pct=critical_area_pct,
    )
