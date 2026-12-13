""".pt fallback backend (task 3b.4).

Spec: `onnx-inference` — ".pt Fallback Retention".

This exists so a human who has READ a parity failure can move one model back
onto its Ultralytics weights by setting `INFERENCE_BACKEND_<MODEL>=pt` and
restarting. It is never selected automatically: an automatic swap would hide
the very divergence the parity suite is built to surface, and would make two
deployments of the same image answer differently for reasons nobody logged.

`ultralytics` (and `torch`) are imported lazily so the API image can keep them
out of the default path; importing this module costs nothing until a fallback
is actually configured.
"""

from __future__ import annotations

import hashlib
import threading
from typing import Dict, List

import numpy as np

from api.schemas.inference import BACKEND_TORCH, Detection
from api.services.model_catalog import (
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_IOU_THRESHOLD,
    DEFAULT_MAX_DETECTIONS,
    ModelNotAvailableError,
    require_model,
    torch_path,
)

_MODELS: Dict[str, object] = {}
#: Digest of each weights file, taken when it was loaded.
_DIGESTS: Dict[str, str] = {}
_MODELS_LOCK = threading.Lock()


def load_model(model: str):
    """The shared `YOLO` object for ``model``, loaded on first use."""
    path = torch_path(require_model(model))
    if not path.exists():
        raise ModelNotAvailableError(f"no .pt weights for '{model}' at {path}")
    key = str(path.resolve())
    with _MODELS_LOCK:
        loaded = _MODELS.get(key)
        if loaded is None:
            from ultralytics import YOLO  # heavy; only when a fallback is used

            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            loaded = YOLO(str(path))
            _DIGESTS[key] = digest
            _MODELS[key] = loaded
    return loaded


def reset_models() -> None:
    with _MODELS_LOCK:
        _MODELS.clear()
        _DIGESTS.clear()


class TorchInferenceService:
    """Ultralytics `.pt` inference, wearing the same two-member seam."""

    backend = BACKEND_TORCH

    def __init__(
        self,
        conf_threshold: float = DEFAULT_CONF_THRESHOLD,
        iou_threshold: float = DEFAULT_IOU_THRESHOLD,
        max_detections: int = DEFAULT_MAX_DETECTIONS,
    ):
        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.max_detections = max_detections

    def model_sha256(self, model: str) -> str:
        """Digest of the weights in memory, not of the file now on disk."""
        load_model(model)
        return _DIGESTS[str(torch_path(model).resolve())]

    def predict(self, model: str, image: np.ndarray) -> List[Detection]:
        yolo = load_model(model)
        result = yolo.predict(
            image,
            conf=self.conf_threshold,
            iou=self.iou_threshold,
            max_det=self.max_detections,
            # `rect=False` forces the SQUARE 640x640 letterbox. Ultralytics
            # defaults to rect=True, which pads a non-square image only to the
            # next multiple of 32 (a 1008x1920 frame becomes 352x640, not
            # 640x640) — a different input tensor, so a different answer. The
            # ONNX graph is exported with a static 640x640 input and cannot do
            # that, so leaving the default here would (a) make the parity suite
            # compare two different questions and (b) make the fallback answer
            # differently from the primary backend in production, which defeats
            # the point of having a fallback.
            rect=False,
            verbose=False,
        )[0]
        names = result.names
        return [
            Detection(
                class_id=int(class_id),
                class_name=names.get(int(class_id), str(int(class_id))),
                confidence=float(min(score, 1.0)),
                bbox=tuple(float(value) for value in box),
            )
            for box, score, class_id in zip(
                result.boxes.xyxy.tolist(),
                result.boxes.conf.tolist(),
                result.boxes.cls.tolist(),
            )
        ]


__all__ = ["TorchInferenceService", "load_model", "reset_models"]
