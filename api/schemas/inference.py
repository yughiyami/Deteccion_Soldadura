"""YOLO inference envelope — FROZEN in Slice 3a, reused verbatim by Slice 3b.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from pydantic import BaseModel, Field

#: Backend identifiers reported in `InferenceResponse.backend`.
BACKEND_PLACEHOLDER = "placeholder"
BACKEND_ONNX = "onnx"
BACKEND_TORCH = "pt"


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
    bbox: Tuple[float, float, float, float]
    #: Additive: present only for stain-like surface detections.
    color_analysis: Optional[ColorAnalysis] = None


class InferenceResponse(BaseModel):
    model: str
    #: Which engine produced the detections — the UI shows it, tests assert it.
    backend: str
    image_width: int
    image_height: int
    detections: List[Detection] = Field(default_factory=list)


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
    "InferenceResponse",
]
