"""Morphological cleanup of the ΔE2000 deviant mask.

Design reference: `Module A Pipeline` step 8 — ``MORPH_OPEN`` (3x3) then
``MORPH_CLOSE`` (5x5), to drop sensor-noise speckle and fill pinholes inside
genuine contaminant patches. The order matters: closing first would fuse
speckle into blobs that the opening can no longer remove.
"""

from __future__ import annotations

import cv2
import numpy as np

OPEN_KERNEL_SIZE = (3, 3)
CLOSE_KERNEL_SIZE = (5, 5)

_OPEN_KERNEL = cv2.getStructuringElement(cv2.MORPH_RECT, OPEN_KERNEL_SIZE)
_CLOSE_KERNEL = cv2.getStructuringElement(cv2.MORPH_RECT, CLOSE_KERNEL_SIZE)


def clean_mask(mask: np.ndarray) -> np.ndarray:
    """Apply ``MORPH_OPEN`` 3x3 then ``MORPH_CLOSE`` 5x5 to a boolean mask."""
    binary = np.asarray(mask, dtype=bool).astype(np.uint8)
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, _OPEN_KERNEL)
    closed = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, _CLOSE_KERNEL)
    return closed.astype(bool)
