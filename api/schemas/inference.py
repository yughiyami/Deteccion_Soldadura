"""YOLO inference envelope — FROZEN in Slice 3a, reused verbatim by Slice 3b.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".
"""

from __future__ import annotations

from typing import List, Tuple

from pydantic import BaseModel, Field

#: Backend identifiers reported in `InferenceResponse.backend`.
BACKEND_PLACEHOLDER = "placeholder"
BACKEND_ONNX = "onnx"
BACKEND_TORCH = "pt"


class Detection(BaseModel):
    """One detected defect. ``bbox`` is ``(x1, y1, x2, y2)`` in pixels."""

    class_id: int
    class_name: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: Tuple[float, float, float, float]


class InferenceResponse(BaseModel):
    model: str
    #: Which engine produced the detections — the UI shows it, tests assert it.
    backend: str
    image_width: int
    image_height: int
    detections: List[Detection] = Field(default_factory=list)


__all__ = [
    "BACKEND_ONNX",
    "BACKEND_PLACEHOLDER",
    "BACKEND_TORCH",
    "Detection",
    "InferenceResponse",
]
