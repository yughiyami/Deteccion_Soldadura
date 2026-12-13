"""ONNX Runtime inference — the PRIMARY backend (tasks 3b.2, 3b.3).

Spec: `onnx-inference` — "ONNX Runtime Serving".
Design: ADR "ONNX session concurrency" + the "ONNX" section.

Two things this module is careful about:

*Sessions.* One `ort.InferenceSession` per model, created once and shared by
every request. A session is thread-safe for concurrent `run()`, and FastAPI
serves our sync endpoints from a threadpool, so sharing is both safe and the
only way to avoid re-loading 12 MB of graph per request. The cache is keyed by
resolved path and guarded by a lock, so two threads racing on the first request
still build exactly one session.

*Post-processing.* The export is `nms=False`: the graph emits raw
`(1, 4 + nc, 8400)` head output, so decoding is OUR job and it must reproduce
what Ultralytics does in Python — same letterbox, same /255 RGB NCHW tensor,
same confidence and IoU thresholds, same per-class NMS. Any drift here shows up
as a parity failure (`tests/parity/test_onnx_parity.py`), which is exactly why
the tolerance harness exists.
"""

from __future__ import annotations

import ast
import hashlib
import threading
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

import cv2
import numpy as np
import onnxruntime as ort

from api.schemas.inference import BACKEND_ONNX, Detection
from api.services.model_catalog import (
    DEFAULT_CONF_THRESHOLD,
    DEFAULT_IOU_THRESHOLD,
    DEFAULT_MAX_DETECTIONS,
    IMAGE_SIZE,
    LETTERBOX_COLOR,
    ModelNotAvailableError,
    intra_op_threads,
    onnx_path,
    require_model,
)

#: Cap for `SessionOptions.intra_op_num_threads` (design ADR says 2-4).
#:
#: 2, deliberately at the bottom of the window. The `api` service is pinned to
#: `--workers 1` (SQLite lock ADR) but FastAPI runs sync endpoints on a large
#: threadpool, so several `run()` calls can be in flight inside this one
#: process; ONNX Runtime's default is "one thread per core", which under that
#: threadpool over-subscribes the CPU and wrecks tail latency. At 2 the worst
#: case stays modest even on the 2-4 core boxes this deploys to, and inference
#: throughput for a 3M-parameter YOLOv8n at 640x640 is dominated by how many
#: requests run concurrently, not by how wide any single one is. Raise it via
#: `ONNX_INTRA_OP_THREADS` (clamped to 4) if a deployment is latency-bound on
#: single requests rather than throughput-bound.
DEFAULT_INTRA_OP_THREADS = 2

_SESSIONS: Dict[str, "LoadedModel"] = {}
_SESSIONS_LOCK = threading.Lock()


class LoadedModel:
    """An `InferenceSession` plus the class-name map baked into its metadata."""

    def __init__(
        self, session: ort.InferenceSession, names: Mapping[int, str], sha256: str
    ):
        self.session = session
        self.names = names
        #: Digest of the exact bytes this session was built from.
        self.sha256 = sha256
        self.input_name = session.get_inputs()[0].name

    def run(self, tensor: np.ndarray) -> np.ndarray:
        return self.session.run(None, {self.input_name: tensor})[0]


def _read_names(session: ort.InferenceSession) -> Dict[int, str]:
    """Ultralytics stores `names` as a stringified dict in ONNX metadata.

    Reading it beats hard-coding a class list: after Slice 5 retrains with a
    different taxonomy the export carries the new names and nothing here needs
    to change.
    """
    raw = session.get_modelmeta().custom_metadata_map.get("names")
    if not raw:
        return {}
    try:
        parsed = ast.literal_eval(raw)
    except (ValueError, SyntaxError):  # pragma: no cover - malformed export
        return {}
    return {int(key): str(value) for key, value in dict(parsed).items()}


def _build_session(path: Path) -> LoadedModel:
    options = ort.SessionOptions()
    options.intra_op_num_threads = intra_op_threads(DEFAULT_INTRA_OP_THREADS)
    # One request already occupies a threadpool slot; parallel graph branches on
    # top of that is the over-subscription the ADR warns about.
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    # Hash and session come from the same bytes: a file replaced later (or while
    # loading) can never be reported as the model that answered.
    weights = path.read_bytes()
    session = ort.InferenceSession(
        weights, sess_options=options, providers=["CPUExecutionProvider"]
    )
    return LoadedModel(session, _read_names(session), hashlib.sha256(weights).hexdigest())


def load_model(model: str) -> LoadedModel:
    """The shared session for ``model``, built on first use."""
    path = onnx_path(require_model(model))
    if not path.exists():
        raise ModelNotAvailableError(
            f"no ONNX export for '{model}' at {path}; "
            "run `python scripts/export_onnx.py`"
        )
    key = str(path.resolve())
    with _SESSIONS_LOCK:
        loaded = _SESSIONS.get(key)
        if loaded is None:
            loaded = _build_session(path)
            _SESSIONS[key] = loaded
    return loaded


def reset_sessions() -> None:
    """Drop every cached session (test/teardown helper)."""
    with _SESSIONS_LOCK:
        _SESSIONS.clear()


# --- pre-processing -------------------------------------------------------


def letterbox(
    image: np.ndarray, size: int = IMAGE_SIZE
) -> Tuple[np.ndarray, float, Tuple[float, float]]:
    """Resize keeping aspect ratio and centre-pad to ``size`` x ``size``.

    Mirrors `ultralytics.data.augment.LetterBox(auto=False, scaleup=True)`,
    which is what a static-shape (`dynamic=False`) export requires. Returns the
    padded image, the scale factor, and the (left, top) padding, which
    :func:`decode` needs to undo the transform.
    """
    height, width = image.shape[:2]
    ratio = min(size / height, size / width)
    unpadded = (int(round(width * ratio)), int(round(height * ratio)))
    dw = (size - unpadded[0]) / 2
    dh = (size - unpadded[1]) / 2

    if (width, height) != unpadded:
        image = cv2.resize(image, unpadded, interpolation=cv2.INTER_LINEAR)
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    padded = cv2.copyMakeBorder(
        image, top, bottom, left, right, cv2.BORDER_CONSTANT, value=LETTERBOX_COLOR
    )
    return padded, ratio, (dw, dh)


def preprocess(
    image: np.ndarray, size: int = IMAGE_SIZE
) -> Tuple[np.ndarray, float, Tuple[float, float]]:
    """BGR uint8 HWC -> normalised RGB float32 NCHW, plus the letterbox params."""
    padded, ratio, pad = letterbox(image, size)
    tensor = padded[..., ::-1].transpose(2, 0, 1)[None]  # BGR->RGB, HWC->NCHW
    return np.ascontiguousarray(tensor, dtype=np.float32) / 255.0, ratio, pad


# --- post-processing ------------------------------------------------------


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> List[int]:
    """Greedy IoU suppression — the same rule as `torchvision.ops.nms`."""
    order = scores.argsort()[::-1]
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    keep: List[int] = []
    while order.size:
        current = order[0]
        keep.append(int(current))
        if order.size == 1:
            break
        rest = order[1:]
        x1 = np.maximum(boxes[current, 0], boxes[rest, 0])
        y1 = np.maximum(boxes[current, 1], boxes[rest, 1])
        x2 = np.minimum(boxes[current, 2], boxes[rest, 2])
        y2 = np.minimum(boxes[current, 3], boxes[rest, 3])
        overlap = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        iou = overlap / (areas[current] + areas[rest] - overlap + 1e-9)
        order = rest[iou <= iou_threshold]
    return keep


def decode(
    raw: np.ndarray,
    ratio: float,
    pad: Tuple[float, float],
    shape: Sequence[int],
    names: Mapping[int, str],
    conf_threshold: float = DEFAULT_CONF_THRESHOLD,
    iou_threshold: float = DEFAULT_IOU_THRESHOLD,
    max_detections: int = DEFAULT_MAX_DETECTIONS,
) -> List[Detection]:
    """Turn a `(1, 4 + nc, N)` head output into image-space detections.

    ``shape`` is the ORIGINAL ``(height, width)``; boxes come back in its
    coordinates, clipped to it.
    """
    predictions = np.asarray(raw)[0].T  # (N, 4 + nc)
    class_scores = predictions[:, 4:]
    class_ids = class_scores.argmax(axis=1)
    # `multi_label=False`, matching Ultralytics' predictor default: one class,
    # the best one, per candidate box.
    scores = class_scores[np.arange(class_scores.shape[0]), class_ids]

    keep = scores >= conf_threshold
    if not keep.any():
        return []
    boxes_xywh = predictions[keep, :4]
    scores = scores[keep]
    class_ids = class_ids[keep]

    half = boxes_xywh[:, 2:4] / 2
    boxes = np.concatenate(
        [boxes_xywh[:, :2] - half, boxes_xywh[:, :2] + half], axis=1
    ).astype(np.float32)

    # Class-aware NMS via the coordinate-offset trick Ultralytics uses: shifting
    # each class into its own region makes cross-class boxes non-overlapping.
    offset = class_ids[:, None].astype(np.float32) * 7680.0
    kept = _nms(boxes + offset, scores, iou_threshold)[:max_detections]

    height, width = int(shape[0]), int(shape[1])
    boxes[:, [0, 2]] -= pad[0]
    boxes[:, [1, 3]] -= pad[1]
    boxes /= ratio
    boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, width)
    boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, height)

    return [
        Detection(
            class_id=int(class_ids[index]),
            class_name=names.get(int(class_ids[index]), str(int(class_ids[index]))),
            confidence=float(min(scores[index], 1.0)),
            bbox=tuple(float(value) for value in boxes[index]),
        )
        for index in kept
    ]


class OnnxInferenceService:
    """The primary `InferenceService`: ONNX Runtime for both models."""

    backend = BACKEND_ONNX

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
        return load_model(model).sha256

    def predict(self, model: str, image: np.ndarray) -> List[Detection]:
        loaded = load_model(model)
        tensor, ratio, pad = preprocess(image)
        return decode(
            loaded.run(tensor),
            ratio,
            pad,
            image.shape[:2],
            loaded.names,
            self.conf_threshold,
            self.iou_threshold,
            self.max_detections,
        )


__all__ = [
    "DEFAULT_INTRA_OP_THREADS",
    "LoadedModel",
    "OnnxInferenceService",
    "decode",
    "letterbox",
    "load_model",
    "preprocess",
    "reset_sessions",
]
