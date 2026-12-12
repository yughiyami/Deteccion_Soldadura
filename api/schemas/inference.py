"""YOLO inference envelope — FROZEN in Slice 3a, reused verbatim by Slice 3b.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from pydantic import BaseModel, Field, FiniteFloat

#: Backend identifiers reported in `InferenceResponse.backend`.
BACKEND_PLACEHOLDER = "placeholder"
BACKEND_ONNX = "onnx"
BACKEND_TORCH = "pt"


#: Bound on the pixel sizes a client may echo back in a ficha context.
MAX_IMAGE_SIDE = 1_000_000

#: How the colour verdict relates to the YOLO class (never overrides it).
AGREEMENT_CONSISTENT = "CONSISTENTE"  # colour agrees; it can never CONFIRM oil
AGREEMENT_CONTRADICTED = "CONTRADICHO"
AGREEMENT_RECLASSIFIED = "RECLASIFICADO"
AGREEMENT_UNVERIFIED = "NO VERIFICADO"


class ColorMetrics(BaseModel):
    rust_fraction: Optional[float] = None
    delta_l: Optional[float] = None
    delta_chroma: Optional[float] = None
    median_chroma: Optional[float] = None
    hue_variance: Optional[float] = None
    valid_pixels: int = 0
    reference_available: bool = False
    color_spread_image: Optional[float] = None
    color_spread_box: Optional[float] = None
    color_spread_local: Optional[float] = None


class ColorAnalysis(BaseModel):
    """Colour-filter annotation of one stain-like detection (surface only)."""

    verdict: str
    cause: Optional[str] = None
    caveat: Optional[str] = None
    pattern: Optional[str] = None
    agreement: str
    metrics: ColorMetrics


class Detection(BaseModel):
    """One detected defect. ``bbox`` is ``(x1, y1, x2, y2)`` in pixels."""

    class_id: int
    class_name: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: Tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
    #: Additive: present only for stain-like surface detections.
    color_analysis: Optional[ColorAnalysis] = None


class InferenceProvenance(BaseModel):
    """What produced a detection list; printed in the ficha PDF.

    Every field except ``backend``, ``image_sha256`` and ``app_version`` may be
    ``None`` when the running service cannot say (no weights file, no git).
    """

    model_name: Optional[str] = None
    backend: str
    model_sha256: Optional[str] = None
    confidence_threshold: Optional[float] = None
    iou_threshold: Optional[float] = None
    #: SHA-256 of the exact bytes uploaded for this run.
    image_sha256: str
    app_version: str
    git_commit: Optional[str] = None
    #: Present on surface responses only: the colour filter is not calibrated.
    colour_filter_status: Optional[str] = None


class InferenceResponse(BaseModel):
    model: str
    #: Which engine produced the detections — the UI shows it, tests assert it.
    backend: str
    image_width: int = Field(ge=0, le=MAX_IMAGE_SIDE)
    image_height: int = Field(ge=0, le=MAX_IMAGE_SIDE)
    detections: List[Detection] = Field(default_factory=list)
    #: Additive: model, thresholds and image hash of this run.
    provenance: Optional[InferenceProvenance] = None


__all__ = [
    "AGREEMENT_CONSISTENT",
    "AGREEMENT_CONTRADICTED",
    "AGREEMENT_RECLASSIFIED",
    "AGREEMENT_UNVERIFIED",
    "BACKEND_ONNX",
    "BACKEND_PLACEHOLDER",
    "BACKEND_TORCH",
    "ColorAnalysis",
    "ColorMetrics",
    "Detection",
    "InferenceProvenance",
    "InferenceResponse",
]
