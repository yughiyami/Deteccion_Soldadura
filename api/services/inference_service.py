"""The YOLO inference seam, and the backend chosen behind it.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint";
      `onnx-inference` — "ONNX Runtime Serving", ".pt Fallback Retention".
Design: ADR "ONNX session concurrency".

Slice 3a froze the seam (``backend`` + ``predict``) and shipped a placeholder
behind it. Slice 3b fills it in: :func:`build_inference_service` reads
``INFERENCE_BACKEND`` (plus per-model overrides) and returns a router that sends
each model to ONNX Runtime — the primary path — or to `.pt`.

Selecting `.pt` is a MANUAL act. There is no code path that reacts to a failed
inference, a missing export, or a parity mismatch by quietly using the other
engine; a backend swap is an operator decision recorded in the environment.

``PlaceholderInferenceService`` stays: integration tests that only care about
the route contract bind it explicitly so they neither need weights on disk nor
pay for a real forward pass.
"""

from __future__ import annotations

import os
from typing import Dict, List, Mapping, Optional, Protocol, runtime_checkable

import numpy as np

from api.schemas.inference import (
    BACKEND_ONNX,
    BACKEND_PLACEHOLDER,
    BACKEND_TORCH,
    Detection,
)
from api.services.model_catalog import (
    BACKEND_ENV,
    BACKEND_ENV_PREFIX,
    MODELS,
    SURFACE,
    WELD,
    ModelNotAvailableError,
    UnknownModelError,
    require_model,
)

#: Reported when the two models run on different engines — the response must
#: not claim a single backend produced detections it did not produce.
BACKEND_MIXED = "mixed"

#: Accepted `INFERENCE_BACKEND` spellings.
_ALIASES = {
    "onnx": BACKEND_ONNX,
    "onnxruntime": BACKEND_ONNX,
    "pt": BACKEND_TORCH,
    "torch": BACKEND_TORCH,
    "ultralytics": BACKEND_TORCH,
}


@runtime_checkable
class InferenceService(Protocol):
    """Two required members. ``backend_for`` is optional (see below)."""

    backend: str

    def predict(self, model: str, image: np.ndarray) -> List[Detection]:
        ...


def resolve_backend(service: object, model: str) -> str:
    """Which engine will answer for ``model``.

    Services that can route per model expose ``backend_for``; the Slice 3a seam
    only promised a flat ``backend`` attribute, so that remains the fallback and
    every existing implementation (and test double) keeps working untouched.
    """
    resolver = getattr(service, "backend_for", None)
    return resolver(model) if callable(resolver) else service.backend


class PlaceholderInferenceService:
    """Validates the model name, returns no detections."""

    backend = BACKEND_PLACEHOLDER

    def predict(self, model: str, image: np.ndarray) -> List[Detection]:
        require_model(model)
        return []


class RoutingInferenceService:
    """Dispatches each model to its configured backend."""

    def __init__(self, backends: Mapping[str, str]):
        self._backends: Dict[str, str] = dict(backends)
        self._services: Dict[str, InferenceService] = {}

    @property
    def backend(self) -> str:
        distinct = set(self._backends.values())
        return distinct.pop() if len(distinct) == 1 else BACKEND_MIXED

    def backend_for(self, model: str) -> str:
        return self._backends[require_model(model)]

    def conf_threshold_for(self, model: str) -> Optional[float]:
        """The confidence threshold the engine serving ``model`` really uses."""
        return getattr(self._service(self.backend_for(model)), "conf_threshold", None)

    def iou_threshold_for(self, model: str) -> Optional[float]:
        return getattr(self._service(self.backend_for(model)), "iou_threshold", None)

    def model_sha256(self, model: str) -> Optional[str]:
        """Digest of the weights the engine serving ``model`` has loaded."""
        digest = getattr(self._service(self.backend_for(model)), "model_sha256", None)
        return digest(model) if callable(digest) else None

    def _service(self, backend: str) -> InferenceService:
        service = self._services.get(backend)
        if service is None:
            if backend == BACKEND_TORCH:
                from api.services.torch_service import TorchInferenceService

                service = TorchInferenceService()
            else:
                from api.services.onnx_service import OnnxInferenceService

                service = OnnxInferenceService()
            self._services[backend] = service
        return service

    def predict(self, model: str, image: np.ndarray) -> List[Detection]:
        return self._service(self.backend_for(model)).predict(model, image)


def _normalise(value: str, source: str) -> str:
    backend = _ALIASES.get(value.strip().lower())
    if backend is None:
        raise ValueError(
            f"{source}='{value}' is not a known backend; "
            f"use one of {', '.join(sorted(_ALIASES))} "
            f"(set via {BACKEND_ENV} / {BACKEND_ENV_PREFIX}<MODEL>)"
        )
    return backend


def build_inference_service(
    env: Optional[Mapping[str, str]] = None,
) -> RoutingInferenceService:
    """Build the router from the environment.

    ``INFERENCE_BACKEND`` sets the default for both models (``onnx`` when
    unset); ``INFERENCE_BACKEND_SURFACE`` / ``INFERENCE_BACKEND_WELD`` override
    one model — the "per-model flag" of task 3b.4, for the realistic case where
    parity fails for exactly one of the two.
    """
    environment = os.environ if env is None else env
    default = environment.get(BACKEND_ENV)
    default_backend = (
        _normalise(default, BACKEND_ENV) if default else BACKEND_ONNX
    )

    backends = {}
    for model in MODELS:
        key = f"{BACKEND_ENV_PREFIX}{model.upper()}"
        override = environment.get(key)
        backends[model] = _normalise(override, key) if override else default_backend
    return RoutingInferenceService(backends)


__all__ = [
    "BACKEND_MIXED",
    "MODELS",
    "SURFACE",
    "WELD",
    "InferenceService",
    "ModelNotAvailableError",
    "PlaceholderInferenceService",
    "RoutingInferenceService",
    "UnknownModelError",
    "build_inference_service",
    "resolve_backend",
]
