"""ROI crop, Otsu-derived Canny and Hough line extraction.

Spec: Requirement "Edge Detection and Line Extraction".
Design: `Module B Pipeline` steps 4-5, plus the "Canny thresholds" ADR.

Two design constraints are load-bearing here:

* The **capture-time bounding box is the SOLE ROI source** (operator-drawn or a
  fixed UI capture guide). A "coarse initial detection" auto-ROI is explicitly
  NOT an option for this slice, so :func:`crop` raises instead of guessing.
* The Otsu threshold is computed **on the ROI**, never on the full frame. Otsu
  operates on intensity, not gradient magnitude, so it is only an approximation
  of an edge threshold; background, fixtures and the high-contrast ArUco patch
  make the full-frame histogram non-bimodal and push the threshold somewhere
  meaningless.

Segments are returned in FULL-FRAME coordinates so that downstream steps (the
bevel vertex, and the root-face band that is deliberately not confined to the
ROI) can all work in one coordinate system.
"""

from __future__ import annotations

from typing import Optional, Tuple

import cv2
import numpy as np

Rect = Tuple[int, int, int, int]

#: Gaussian pre-blur kernel; suppresses sensor noise before Canny.
DEFAULT_GAUSSIAN_KSIZE = 5
#: Canny low threshold as a fraction of the Otsu threshold (ADR: lo = 0.5 t).
CANNY_LOW_RATIO = 0.5
#: HoughLinesP accumulator threshold.
DEFAULT_HOUGH_THRESHOLD = 40
#: ``minLineLength`` as a fraction of the ROI height (design step 5).
DEFAULT_MIN_LINE_LENGTH_RATIO = 0.15
#: ``maxLineGap``, moderate per design step 5.
DEFAULT_MAX_LINE_GAP = 8
#: Angular resolution of the Hough accumulator (half a degree).
HOUGH_THETA = np.pi / 360.0


def crop(image: np.ndarray, bbox: Optional[Rect]) -> np.ndarray:
    """Crop to the required capture-time bounding box ``(x, y, w, h)``."""
    array = np.asarray(image)
    if bbox is None:
        raise ValueError(
            "a capture-time bounding box is required; automatic ROI detection "
            "is out of scope for this capability"
        )
    x, y, w, h = (int(v) for v in bbox)
    height, width = array.shape[:2]
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
        raise ValueError(f"bounding box {bbox!r} does not fit inside the frame")
    return array[y : y + h, x : x + w]


def to_blurred_gray(
    image: np.ndarray, ksize: int = DEFAULT_GAUSSIAN_KSIZE
) -> np.ndarray:
    """Greyscale + Gaussian blur, the Canny pre-processing of design step 5."""
    array = np.asarray(image)
    gray = cv2.cvtColor(array, cv2.COLOR_BGR2GRAY) if array.ndim == 3 else array
    return cv2.GaussianBlur(gray, (ksize, ksize), 0)


def otsu_canny_thresholds(gray: np.ndarray) -> Tuple[float, float]:
    """``(low, high)`` Canny thresholds derived from Otsu on ``gray``."""
    high, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return CANNY_LOW_RATIO * float(high), float(high)


def canny(gray: np.ndarray) -> np.ndarray:
    low, high = otsu_canny_thresholds(gray)
    return cv2.Canny(gray, low, high)


def hough_segments(
    edge_image: np.ndarray,
    min_line_length: float,
    hough_threshold: int = DEFAULT_HOUGH_THRESHOLD,
    max_line_gap: int = DEFAULT_MAX_LINE_GAP,
) -> np.ndarray:
    """Probabilistic Hough segments as an ``(N, 4)`` float array."""
    lines = cv2.HoughLinesP(
        edge_image,
        1,
        HOUGH_THETA,
        threshold=int(hough_threshold),
        minLineLength=float(min_line_length),
        maxLineGap=int(max_line_gap),
    )
    if lines is None:
        return np.empty((0, 4), dtype=np.float64)
    return lines.reshape(-1, 4).astype(np.float64)


def extract_segments(
    image: np.ndarray,
    bbox: Optional[Rect],
    *,
    gaussian_ksize: int = DEFAULT_GAUSSIAN_KSIZE,
    hough_threshold: int = DEFAULT_HOUGH_THRESHOLD,
    min_line_length_ratio: float = DEFAULT_MIN_LINE_LENGTH_RATIO,
    max_line_gap: int = DEFAULT_MAX_LINE_GAP,
) -> np.ndarray:
    """Full step 4-5 chain, returning ``(N, 4)`` segments in frame coordinates."""
    roi = crop(image, bbox)
    gray = to_blurred_gray(roi, gaussian_ksize)
    segments = hough_segments(
        canny(gray),
        min_line_length=min_line_length_ratio * roi.shape[0],
        hough_threshold=hough_threshold,
        max_line_gap=max_line_gap,
    )
    if len(segments):
        x, y = int(bbox[0]), int(bbox[1])
        segments[:, [0, 2]] += x
        segments[:, [1, 3]] += y
    return segments
