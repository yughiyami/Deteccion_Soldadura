"""Upload decoding — the single entry point for untrusted image bytes.

Design: ADR "Image transport" (multipart/form-data, never base64 JSON).

Everything downstream (both CV modules, ONNX pre-processing) expects an 8-bit
BGR ``numpy`` array, so decoding happens exactly once, here, and a malformed
upload becomes an HTTP 422 instead of an OpenCV exception surfacing as a 500.
"""

from __future__ import annotations

import cv2
import numpy as np
from fastapi import UploadFile


class InvalidImageError(ValueError):
    """The uploaded bytes could not be decoded as an image."""

    http_status = 422


def read_upload(file: UploadFile) -> bytes:
    """The raw uploaded bytes (what the image hash in the record is taken from)."""
    payload = file.file.read()
    if not payload:
        raise InvalidImageError("uploaded image is empty")
    return payload


def decode_bytes(payload: bytes) -> np.ndarray:
    """Decode image bytes into an 8-bit 3-channel BGR array."""
    image = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise InvalidImageError("uploaded file is not a decodable image")
    return image


def decode_upload(file: UploadFile) -> np.ndarray:
    """Decode an `UploadFile` into an 8-bit 3-channel BGR array."""
    return decode_bytes(read_upload(file))


def encode_png(image: np.ndarray) -> bytes:
    ok, buffer = cv2.imencode(".png", image)
    if not ok:  # pragma: no cover - cv2 only fails here on a malformed array
        raise InvalidImageError("image could not be PNG-encoded")
    return buffer.tobytes()


__all__ = ["InvalidImageError", "decode_bytes", "decode_upload", "encode_png", "read_upload"]
