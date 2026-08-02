"""Per-image px/mm calibration from a printed ArUco marker.

Spec: Requirements "Per-Image Calibration" and "Minimum Resolution Threshold".
Design: `Module B Pipeline` steps 2-3 and the "Reference object (Module B)" ADR.

K is derived from the marker's four corners in THIS capture and is never reused
across captures: optical scale changes with every camera pose, so a cached K
would silently mis-scale both the angle band and the root gap.

Detection follows the same shape as Module A's ``modules.contaminant.alignment``
(shared dictionary default, ``ArucoDetector``, ``{id: (4, 2) corners}``), but the
output is a scalar scale factor rather than a homography.

Assumption (design, "Assumptions & Limits"): the marker MUST be coplanar with
the joint and as close as practical to the ROI. Under the perpendicular-camera
model, optical scale varies with distance, so a non-coplanar marker yields a K
that is valid nowhere near the measurement.

``cv2.aruco`` ships only in `opencv-contrib-python`; see the design's
"Dependencies: OpenCV package conflict" section.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import cv2
import numpy as np

#: Marker dictionary; must match the markers printed for the cell. Same default
#: as Module A so a single printed marker serves both inspections.
DEFAULT_ARUCO_DICT_ID = cv2.aruco.DICT_4X4_50

#: Printed side length of the reference marker, in millimetres.
DEFAULT_MARKER_SIDE_MM = 10.0

#: Minimum px/mm derived generically from the +/-0.5 mm measurement tolerance.
MINIMUM_K_PX_MM = 5.0


@dataclass(frozen=True)
class CalibrationResult:
    """Outcome of the per-image calibration step."""

    found: bool
    #: Pixels per millimetre for THIS capture; ``None`` when no marker was found.
    k_px_mm: Optional[float] = None
    marker_id: Optional[int] = None
    #: The (4, 2) marker corner array used to derive K.
    corners: Optional[np.ndarray] = None


def _detector(dictionary_id: int) -> "cv2.aruco.ArucoDetector":
    dictionary = cv2.aruco.getPredefinedDictionary(dictionary_id)
    return cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())


def detect_markers(
    image: np.ndarray,
    dictionary_id: int = DEFAULT_ARUCO_DICT_ID,
) -> Dict[int, np.ndarray]:
    """Detect ArUco markers, returning ``{marker_id: (4, 2) corner array}``."""
    corners, ids, _ = _detector(dictionary_id).detectMarkers(np.asarray(image))
    if ids is None or len(ids) == 0:
        return {}
    return {
        int(marker_id): np.asarray(corner, dtype=np.float64).reshape(4, 2)
        for marker_id, corner in zip(np.asarray(ids).ravel(), corners)
    }


def mean_side_px(corners: np.ndarray) -> float:
    """Mean length of the marker quad's four sides, in pixels.

    Averaging all four sides rather than taking one edge cancels most of the
    residual perspective/rounding error of the corner refinement.
    """
    quad = np.asarray(corners, dtype=np.float64).reshape(4, 2)
    return float(np.linalg.norm(np.roll(quad, -1, axis=0) - quad, axis=1).mean())


def calibrate(
    image: np.ndarray,
    marker_side_mm: float = DEFAULT_MARKER_SIDE_MM,
    dictionary_id: int = DEFAULT_ARUCO_DICT_ID,
) -> CalibrationResult:
    """Derive K (px/mm) for this capture from the reference marker.

    When several markers are visible the lowest id wins, so the result is
    deterministic for a given capture.
    """
    markers = detect_markers(image, dictionary_id)
    if not markers:
        return CalibrationResult(found=False)

    marker_id = min(markers)
    corners = markers[marker_id]
    return CalibrationResult(
        found=True,
        k_px_mm=mean_side_px(corners) / float(marker_side_mm),
        marker_id=marker_id,
        corners=corners,
    )


def meets_minimum_resolution(
    k_px_mm: Optional[float],
    minimum_k_px_mm: float = MINIMUM_K_PX_MM,
) -> bool:
    """``True`` when K clears the minimum-resolution floor.

    Below the floor the pipeline SHALL NOT attempt angle/gap computation: a
    single pixel of edge-localisation error would already exceed the +/-0.5 mm
    tolerance the acceptance ranges are written against.
    """
    if k_px_mm is None:
        return False
    return float(k_px_mm) >= float(minimum_k_px_mm)
