"""YOLO inference service — PLACEHOLDER implementation (Slice 3a).

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".
Design: ADR "ONNX session concurrency".

Slice 3a freezes the ROUTE and SCHEMA contract only. Slice 3b implements
``OnnxInferenceService`` (one shared `ort.InferenceSession` per model, capped
`intra_op_num_threads`) and rebinds ``api.dependencies.get_inference_service`` to
it. Nothing in `api/routers/inference.py` changes: the protocol below is the
whole seam.

The placeholder deliberately reports ``backend="placeholder"`` and an empty
detection list rather than fabricating boxes — a client can tell that no model
is wired yet, and no fake defect can reach a ficha.
"""

from __future__ import annotations

from typing import List, Protocol, runtime_checkable

import numpy as np

from api.schemas.inference import BACKEND_PLACEHOLDER, Detection

#: The models the API exposes. `/inference/{model}` 404s on anything else.
SURFACE = "surface"
WELD = "weld"
MODELS = (SURFACE, WELD)


class UnknownModelError(LookupError):
    """Requested model name is not one of :data:`MODELS`."""

    http_status = 404

    def __init__(self, model: str):
        super().__init__(f"unknown model; expected one of {', '.join(MODELS)}")
        self.model = model


@runtime_checkable
class InferenceService(Protocol):
    """The seam Slice 3b implements. Two members, both required."""

    backend: str

    def predict(self, model: str, image: np.ndarray) -> List[Detection]:
        ...


class PlaceholderInferenceService:
    """Validates the model name, returns no detections."""

    backend = BACKEND_PLACEHOLDER

    def predict(self, model: str, image: np.ndarray) -> List[Detection]:
        if model not in MODELS:
            raise UnknownModelError(model)
        return []


__all__ = [
    "MODELS",
    "SURFACE",
    "WELD",
    "InferenceService",
    "PlaceholderInferenceService",
    "UnknownModelError",
]
