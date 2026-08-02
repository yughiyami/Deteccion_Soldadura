"""Where the two YOLO models live, and the numbers both backends must share.

Spec: `onnx-inference` — "ONNX Export of Both YOLO Models".
Design: "ONNX" section (export flags, letterbox/NMS parity).

This module is deliberately dependency-free (stdlib only). `scripts/export_onnx.py`
runs in a training environment that may have `ultralytics` but no `onnxruntime`,
and `api/services/onnx_service.py` runs in the API container that has ONNX
Runtime but must never import `torch`. Both import their paths and thresholds
from HERE so an export and the runtime that consumes it cannot drift apart.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Model names as they appear in the URL: `/inference/{surface,weld}`.
SURFACE = "surface"
WELD = "weld"
MODELS = (SURFACE, WELD)

#: Repository root, resolved from this file so cwd never matters.
REPO_ROOT = Path(__file__).resolve().parents[2]

WEIGHTS_DIR = REPO_ROOT / "models"

#: `.pt` weights committed in the repo. Slice 5 overwrites these and re-runs the
#: export script; the names must stay stable for that to work.
TORCH_WEIGHTS = {
    SURFACE: WEIGHTS_DIR / "surface_model.pt",
    WELD: WEIGHTS_DIR / "welding_model.pt",
}

# --- Export + inference constants (design.md "ONNX") ----------------------

ONNX_OPSET = 12
#: `dynamic=False`: a static 1x3x640x640 graph lets ONNX Runtime pre-allocate and
#: makes the letterbox geometry a compile-time constant on both sides.
ONNX_DYNAMIC = False
IMAGE_SIZE = 640
#: Letterbox fill, matching `ultralytics.data.augment.LetterBox`.
LETTERBOX_COLOR = (114, 114, 114)

#: Ultralytics' own defaults, and what `app.py`'s confidence slider ships with
#: (0.25). Both backends MUST use these or the parity test compares two
#: different questions.
DEFAULT_CONF_THRESHOLD = 0.25
DEFAULT_IOU_THRESHOLD = 0.7
DEFAULT_MAX_DETECTIONS = 300

#: Envelope for the ONNX Runtime intra-op thread cap (design ADR "ONNX session
#: concurrency" says 2-4; see `onnx_service.DEFAULT_INTRA_OP_THREADS`).
MIN_INTRA_OP_THREADS = 2
MAX_INTRA_OP_THREADS = 4

#: Selects the `.pt` fallback. MANUAL only — nothing in the code path may set
#: this on its own (see `onnx-inference` spec, ".pt Fallback Retention").
BACKEND_ENV = "INFERENCE_BACKEND"
#: Per-model override, e.g. `INFERENCE_BACKEND_SURFACE=pt`.
BACKEND_ENV_PREFIX = "INFERENCE_BACKEND_"
#: Overrides `onnx_service.DEFAULT_INTRA_OP_THREADS` (clamped to 2-4).
INTRA_OP_THREADS_ENV = "ONNX_INTRA_OP_THREADS"


class UnknownModelError(LookupError):
    """Requested model name is not one of :data:`MODELS`."""

    http_status = 404

    def __init__(self, model: str):
        super().__init__(f"unknown model; expected one of {', '.join(MODELS)}")
        self.model = model


class ModelNotAvailableError(RuntimeError):
    """The weights this backend needs are not on disk.

    Raised INSTEAD of silently falling back to the other backend: swapping
    engines is a human decision made through :data:`BACKEND_ENV`.
    """

    http_status = 503


def require_model(model: str) -> str:
    if model not in MODELS:
        raise UnknownModelError(model)
    return model


def torch_path(model: str) -> Path:
    """`.pt` weights for ``model`` (fallback backend, and the export source)."""
    return TORCH_WEIGHTS[require_model(model)]


def onnx_path(model: str) -> Path:
    """`.onnx` export for ``model`` — always the `.pt` name with a new suffix."""
    return torch_path(model).with_suffix(".onnx")


def intra_op_threads(default: int) -> int:
    """Read :data:`INTRA_OP_THREADS_ENV`, clamped into the ADR's 2-4 window."""
    raw = os.environ.get(INTRA_OP_THREADS_ENV)
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return max(MIN_INTRA_OP_THREADS, min(MAX_INTRA_OP_THREADS, value))


__all__ = [
    "BACKEND_ENV",
    "BACKEND_ENV_PREFIX",
    "DEFAULT_CONF_THRESHOLD",
    "DEFAULT_IOU_THRESHOLD",
    "DEFAULT_MAX_DETECTIONS",
    "IMAGE_SIZE",
    "INTRA_OP_THREADS_ENV",
    "LETTERBOX_COLOR",
    "MODELS",
    "ONNX_DYNAMIC",
    "ONNX_OPSET",
    "SURFACE",
    "WELD",
    "ModelNotAvailableError",
    "UnknownModelError",
    "intra_op_threads",
    "onnx_path",
    "require_model",
    "torch_path",
]
