"""Provenance of one inference: which model, which thresholds, which image.

An inspection record is only defensible if it says WHAT produced it. Every
inference response therefore carries an :class:`InferenceProvenance`, and the
ficha PDF prints it.

Cost control
------------
The model hash is taken by the engine when it loads the weights, so it names the
model that answered even if the file on disk was replaced afterwards. Services
that do not expose it fall back to hashing the file, cached by ``(resolved path,
mtime_ns, size)``. The commit is resolved once per process.

Nothing here can fail a request: a missing model file, an absent git binary or a
service that exposes no thresholds all degrade to ``None``, which the PDF prints
as "No registrado".
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple

from api.schemas.inference import BACKEND_ONNX, BACKEND_TORCH, InferenceProvenance
from api.services.model_catalog import REPO_ROOT, onnx_path, torch_path

#: Single source of the API version; `api.main` re-exports it.
APP_VERSION = "0.1.0"

#: Environment override for deployments without a git checkout (docker image).
GIT_COMMIT_ENV = "APP_GIT_COMMIT"

#: Label printed next to colour-filter verdicts. Not calibrated on real photos.
COLOR_FILTER_STATUS = "sin calibrar con fotos reales"

_COMMIT_PATTERN = re.compile(r"^[0-9a-fA-F]{7,40}$|^[A-Za-z0-9._-]{1,40}$")
_CHUNK = 1024 * 1024

_HASHES: Dict[Tuple[str, int, int], str] = {}
_HASH_LOCK = threading.Lock()
_COMMIT: Dict[str, Optional[str]] = {}
_COMMIT_LOCK = threading.Lock()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_sha256(path: Path) -> Optional[str]:
    """SHA-256 of a file, cached per file version; ``None`` when it is absent."""
    try:
        resolved = Path(path).resolve()
        stat = resolved.stat()
    except OSError:
        return None
    key = (str(resolved), stat.st_mtime_ns, stat.st_size)
    with _HASH_LOCK:
        cached = _HASHES.get(key)
    if cached is not None:
        return cached
    try:
        value = _digest_file(resolved)
    except OSError:
        return None
    with _HASH_LOCK:
        _HASHES[key] = value
    return value


def git_commit() -> Optional[str]:
    """Short commit of the running code, when cheaply known; otherwise ``None``.

    ``APP_GIT_COMMIT`` wins (images are built without `.git`); else one
    ``git rev-parse`` per process. The value is validated, so a hostile
    environment cannot inject free text into a signed document.
    """
    with _COMMIT_LOCK:
        if "value" in _COMMIT:
            return _COMMIT["value"]
        candidate = os.environ.get(GIT_COMMIT_ENV, "").strip() or _ask_git()
        value = candidate if candidate and _COMMIT_PATTERN.match(candidate) else None
        _COMMIT["value"] = value
        return value


def _ask_git() -> Optional[str]:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return (completed.stdout or "").strip() or None


def model_file(model: str, backend: str) -> Optional[Path]:
    """The weights file that answers for ``model`` on ``backend``."""
    if backend == BACKEND_ONNX:
        return onnx_path(model)
    if backend == BACKEND_TORCH:
        return torch_path(model)
    return None


def _threshold(service: object, model: str, name: str) -> Optional[float]:
    per_model = getattr(service, f"{name}_for", None)
    value = per_model(model) if callable(per_model) else getattr(service, name, None)
    return float(value) if isinstance(value, (int, float)) else None


def _model_sha256(service: object, model: str, path: Optional[Path]) -> Optional[str]:
    if path is None:
        return None
    loaded = getattr(service, "model_sha256", None)
    return loaded(model) if callable(loaded) else file_sha256(path)


def build(
    service: object,
    model: str,
    backend: str,
    image_bytes: bytes,
    *,
    colour_filter: bool = False,
) -> InferenceProvenance:
    """Everything needed to say what produced a detection list."""
    path = model_file(model, backend)
    return InferenceProvenance(
        model_name=path.name if path else None,
        backend=backend,
        model_sha256=_model_sha256(service, model, path),
        confidence_threshold=_threshold(service, model, "conf_threshold"),
        iou_threshold=_threshold(service, model, "iou_threshold"),
        image_sha256=sha256_bytes(image_bytes),
        app_version=APP_VERSION,
        git_commit=git_commit(),
        colour_filter_status=COLOR_FILTER_STATUS if colour_filter else None,
    )


def reset_caches() -> None:
    """Forget cached hashes and the commit (test helper)."""
    with _HASH_LOCK:
        _HASHES.clear()
    with _COMMIT_LOCK:
        _COMMIT.clear()


__all__ = [
    "APP_VERSION",
    "COLOR_FILTER_STATUS",
    "GIT_COMMIT_ENV",
    "build",
    "file_sha256",
    "git_commit",
    "model_file",
    "reset_caches",
    "sha256_bytes",
]
