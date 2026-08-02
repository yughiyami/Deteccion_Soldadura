"""Spatial registration of a production capture to the golden-pattern frame.

Spec: Requirement "Spatial Alignment via ArUco Homography".
Design: `Module A Pipeline` step 1.

ΔE2000 is highly sensitive to spatial misregistration, so this gate runs BEFORE
any colour comparison. Alignment is valid only when (a) an ArUco marker shared
with the reference image is detected in the capture AND (b) the homography
re-projection error of the marker corners is at or below the tolerance
(default 2.0 px).

`cv2.aruco` ships only in `opencv-contrib-python`. See the design's
"Dependencies: OpenCV package conflict" section — the `api` image must uninstall
the bare/headless OpenCV variants after install or this module raises
``AttributeError: module 'cv2' has no attribute 'aruco'`` at runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import cv2
import numpy as np

#: Maximum homography re-projection error of the marker corners, in pixels.
DEFAULT_REPROJECTION_TOLERANCE_PX = 2.0

#: Default marker dictionary; must match the markers printed for the cell.
DEFAULT_ARUCO_DICT_ID = cv2.aruco.DICT_4X4_50

FAILURE_MARKER_NOT_FOUND_IN_CAPTURE = "marker_not_found_in_capture"
FAILURE_MARKER_NOT_FOUND_IN_REFERENCE = "marker_not_found_in_reference"
FAILURE_TOLERANCE_EXCEEDED = "tolerance_exceeded"


@dataclass(frozen=True)
class AlignmentResult:
    """Outcome of the alignment gate."""

    aligned: bool
    #: Capture warped into the pattern reference frame (``None`` on failure).
    warped: Optional[np.ndarray] = None
    #: Boolean mask of reference-frame pixels actually covered by the warped
    #: capture. Pixels outside it carry no capture data and must be excluded
    #: from every colour statistic.
    coverage: Optional[np.ndarray] = None
    reprojection_error_px: Optional[float] = None
    failure: Optional[str] = None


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


def reprojection_error(
    homography: np.ndarray,
    capture_points: np.ndarray,
    reference_points: np.ndarray,
) -> float:
    """Worst-corner re-projection error, in pixels.

    The design says "the homography re-projection error of the marker corners";
    the MAX corner error is used rather than an RMS because it is the
    conservative reading of a safety gate — a single badly-registered corner
    means the ΔE2000 comparison is unreliable in that part of the frame.
    """
    projected = cv2.perspectiveTransform(
        capture_points.reshape(-1, 1, 2).astype(np.float64), homography
    ).reshape(-1, 2)
    return float(np.linalg.norm(projected - reference_points, axis=1).max())


def align(
    capture: np.ndarray,
    reference: np.ndarray,
    tolerance_px: float = DEFAULT_REPROJECTION_TOLERANCE_PX,
    dictionary_id: int = DEFAULT_ARUCO_DICT_ID,
) -> AlignmentResult:
    """Warp ``capture`` into ``reference``'s frame using shared ArUco markers."""
    reference_markers = detect_markers(reference, dictionary_id)
    if not reference_markers:
        return AlignmentResult(
            aligned=False, failure=FAILURE_MARKER_NOT_FOUND_IN_REFERENCE
        )

    capture_markers = detect_markers(capture, dictionary_id)
    shared = sorted(set(reference_markers) & set(capture_markers))
    if not shared:
        return AlignmentResult(
            aligned=False, failure=FAILURE_MARKER_NOT_FOUND_IN_CAPTURE
        )

    capture_points = np.vstack([capture_markers[i] for i in shared])
    reference_points = np.vstack([reference_markers[i] for i in shared])

    homography, _ = cv2.findHomography(capture_points, reference_points, 0)
    if homography is None:
        return AlignmentResult(
            aligned=False, failure=FAILURE_TOLERANCE_EXCEEDED
        )

    error = reprojection_error(homography, capture_points, reference_points)
    if error > float(tolerance_px):
        return AlignmentResult(
            aligned=False,
            reprojection_error_px=error,
            failure=FAILURE_TOLERANCE_EXCEEDED,
        )

    height, width = reference.shape[:2]
    warped = cv2.warpPerspective(capture, homography, (width, height))
    coverage = (
        cv2.warpPerspective(
            np.ones(capture.shape[:2], dtype=np.uint8),
            homography,
            (width, height),
            flags=cv2.INTER_NEAREST,
        )
        > 0
    )
    return AlignmentResult(
        aligned=True,
        warped=warped,
        coverage=coverage,
        reprojection_error_px=error,
    )
