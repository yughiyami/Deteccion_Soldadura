"""Golden pattern value object and inspection configuration.

Design reference: `Module A Pipeline` (capture-time validation preamble) and
the SQLite Schema entry for `patterns.signature_json`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from . import alignment as alignment_module
from . import color, signature as signature_module
from .delta_e import DEFAULT_K
from .rules import (
    CRITICAL_AREA_THRESHOLD_PCT,
    GLOBAL_AREA_THRESHOLD_PCT,
    MIN_VALID_AREA_RATIO,
)
from .signature import PatternSignature

#: (x, y, w, h) rectangle in the pattern reference frame.
Rect = Tuple[int, int, int, int]


class PatternCaptureError(ValueError):
    """Raised when a golden-pattern reference image cannot be accepted.

    This is a pattern-CREATION error, explicitly distinct from (and never
    reported as) the production NO MEDIBLE cause "reference marker not found in
    capture" — no measurement was attempted.
    """


@dataclass(frozen=True)
class GoldenPattern:
    """A stored golden pattern: reference frame + capture-time signature."""

    #: BGR reference capture; the alignment target for every production frame.
    reference_image: np.ndarray
    #: Capture-time signature. NEVER recomputed from a production capture.
    signature: PatternSignature
    #: Inspected region in the reference frame; ``None`` means the whole frame.
    roi: Optional[Rect] = None
    #: Critical sub-zone near the bevel; ``None`` disables the critical rule.
    critical_zone: Optional[Rect] = None
    pattern_id: Optional[str] = None
    material: Optional[str] = None
    lote: Optional[str] = None


@dataclass(frozen=True)
class InspectionConfig:
    """Tunable thresholds. Every default comes from the design/ADRs."""

    k: float = DEFAULT_K
    alignment_tolerance_px: float = alignment_module.DEFAULT_REPROJECTION_TOLERANCE_PX
    global_threshold_pct: float = GLOBAL_AREA_THRESHOLD_PCT
    critical_threshold_pct: float = CRITICAL_AREA_THRESHOLD_PCT
    min_valid_area_ratio: float = MIN_VALID_AREA_RATIO
    specular_l_min: float = color.SPECULAR_L_MIN
    specular_chroma_max: float = color.SPECULAR_CHROMA_MAX
    aruco_dictionary_id: int = alignment_module.DEFAULT_ARUCO_DICT_ID


DEFAULT_CONFIG = InspectionConfig()


def crop(image: np.ndarray, rect: Optional[Rect]) -> np.ndarray:
    if rect is None:
        return image
    x, y, w, h = rect
    return image[y : y + h, x : x + w]


def rect_mask(shape: Tuple[int, int], rect: Optional[Rect]) -> np.ndarray:
    """Boolean mask of ``rect`` over a frame of ``shape`` (H, W)."""
    mask = np.zeros(shape, dtype=bool)
    if rect is None:
        mask[:] = True
        return mask
    x, y, w, h = rect
    mask[y : y + h, x : x + w] = True
    return mask


def create_golden_pattern(
    reference_image: np.ndarray,
    roi: Optional[Rect] = None,
    critical_zone: Optional[Rect] = None,
    *,
    pattern_id: Optional[str] = None,
    material: Optional[str] = None,
    lote: Optional[str] = None,
    aruco_dictionary_id: int = alignment_module.DEFAULT_ARUCO_DICT_ID,
) -> GoldenPattern:
    """Validate a reference capture and compute its signature ONCE.

    Spec: "Golden Pattern Management" — a reference image without a detectable
    ArUco marker is rejected and never stored, because Module A's alignment
    gate needs a marker in BOTH the reference and every production capture.
    """
    if not alignment_module.detect_markers(reference_image, aruco_dictionary_id):
        raise PatternCaptureError(
            "no ArUco marker in reference image — pattern not stored"
        )

    region_lab = color.to_lab(crop(reference_image, roi))
    return GoldenPattern(
        reference_image=reference_image,
        signature=signature_module.compute_signature(region_lab),
        roi=roi,
        critical_zone=critical_zone,
        pattern_id=pattern_id,
        material=material,
        lote=lote,
    )
