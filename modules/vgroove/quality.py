"""Capture sharpness gate (variance of the Laplacian).

Spec: Requirement "Blurry Image Detection".
Design: `Module B Pipeline` step 1 — this gate runs FIRST. A defocused capture
produces smeared Canny edges and a Hough fit whose angle looks plausible but is
meaningless, so the pipeline must refuse to measure rather than emit a confident
wrong number.

The result is NO MEDIBLE "image blurry", never RECHAZADO: nothing was measured.
"""

from __future__ import annotations

import cv2
import numpy as np

#: Variance-of-Laplacian floor for an acceptable capture. The design does not
#: fix a number; 100.0 is the widely used default for 8-bit greyscale and sits
#: two orders of magnitude below a well-focused joint capture and an order of
#: magnitude above a defocused one.
DEFAULT_BLUR_THRESHOLD = 100.0


def _as_gray(image: np.ndarray) -> np.ndarray:
    array = np.asarray(image)
    if array.ndim == 3:
        return cv2.cvtColor(array, cv2.COLOR_BGR2GRAY)
    return array


def variance_of_laplacian(image: np.ndarray) -> float:
    """Sharpness metric: variance of the Laplacian response, higher is sharper."""
    return float(cv2.Laplacian(_as_gray(image), cv2.CV_64F).var())


def is_sharp(image: np.ndarray, threshold: float = DEFAULT_BLUR_THRESHOLD) -> bool:
    """``True`` when the capture is sharp enough to attempt geometry on."""
    return variance_of_laplacian(image) >= float(threshold)
