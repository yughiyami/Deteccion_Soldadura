"""Synthetic fixtures for Module A (contaminant detection) unit tests.

Everything here is generated programmatically so the tests have *known ground
truth*: exact contaminated-area percentages, exact specular coverage, and real
``cv2.aruco`` markers rendered into the image (not placeholders) so the
alignment gate can be exercised end to end.

Frame layout (400x400 BGR)::

    +--------------------------------------------------+
    | [aruco id=7]                      [aruco id=11]   |  markers outside ROI
    |                                                   |
    |   +-------------------------------------------+   |
    |   |                 ROI                       |   |
    |   |                                           |   |
    |   |   +-----------------------------------+   |   |
    |   |   |        CRITICAL SUB-ZONE          |   |   |  "near bevel"
    +---+---+-----------------------------------+---+---+

The markers are deliberately placed OUTSIDE the inspection ROI so they do not
contribute to the deviant-area statistics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

# --- Frame geometry -------------------------------------------------------

FRAME_H = 400
FRAME_W = 400

ARUCO_DICT_ID = cv2.aruco.DICT_4X4_50
MARKER_SIDE_PX = 80
#: (marker_id, top-left x, top-left y)
MARKER_PLACEMENTS = ((7, 10, 10), (11, 280, 10))

#: Inspection ROI as (x, y, w, h) in the golden-pattern reference frame.
ROI = (40, 140, 320, 220)
#: Critical sub-zone near the bevel as (x, y, w, h); nested inside ROI.
CRITICAL_ZONE = (40, 320, 320, 40)

ROI_AREA = ROI[2] * ROI[3]
CRITICAL_AREA = CRITICAL_ZONE[2] * CRITICAL_ZONE[3]

#: Clean steel-ish base colour (BGR) and its per-pixel sensor noise.
BASE_BGR = (130, 128, 126)
NOISE_SIGMA = 1.5

#: Strongly deviant contaminant colour (oil/oxide-like), far from BASE in dE2000.
CONTAMINANT_BGR = (40, 70, 150)
#: Near-white, low-chroma colour used to synthesise specular blowout.
SPECULAR_BGR = (252, 252, 252)


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def area(self) -> int:
        return self.w * self.h


def _draw_markers(canvas: np.ndarray, placements=MARKER_PLACEMENTS) -> None:
    dictionary = cv2.aruco.getPredefinedDictionary(ARUCO_DICT_ID)
    for marker_id, x, y in placements:
        marker = cv2.aruco.generateImageMarker(dictionary, marker_id, MARKER_SIDE_PX)
        canvas[y : y + MARKER_SIDE_PX, x : x + MARKER_SIDE_PX] = marker[:, :, None]


def render_frame(
    *,
    seed: int,
    with_markers: bool = True,
    marker_placements=MARKER_PLACEMENTS,
    base_bgr=BASE_BGR,
    noise_sigma: float = NOISE_SIGMA,
    contaminant_rects: tuple[Rect, ...] = (),
    specular_rects: tuple[Rect, ...] = (),
) -> np.ndarray:
    """Render a synthetic BGR frame with optional markers/contaminant/specular."""
    rng = np.random.default_rng(seed)
    canvas = np.empty((FRAME_H, FRAME_W, 3), dtype=np.float32)
    canvas[:] = np.asarray(base_bgr, dtype=np.float32)
    canvas += rng.normal(0.0, noise_sigma, canvas.shape).astype(np.float32)

    for rect in contaminant_rects:
        canvas[rect.y : rect.y + rect.h, rect.x : rect.x + rect.w] = np.asarray(
            CONTAMINANT_BGR, dtype=np.float32
        ) + rng.normal(0.0, noise_sigma, (rect.h, rect.w, 3)).astype(np.float32)

    for rect in specular_rects:
        canvas[rect.y : rect.y + rect.h, rect.x : rect.x + rect.w] = np.asarray(
            SPECULAR_BGR, dtype=np.float32
        )

    frame = np.clip(canvas, 0, 255).astype(np.uint8)
    if with_markers:
        _draw_markers(frame, marker_placements)
    return frame


# --- Golden pattern -------------------------------------------------------


def golden_pattern_image(*, seed: int = 0, with_marker: bool = True) -> np.ndarray:
    """Clean reference capture, with or without a rendered ArUco marker."""
    return render_frame(seed=seed, with_markers=with_marker)


def pattern_region_pixels(image: np.ndarray) -> np.ndarray:
    """ROI pixels of a reference image, shaped (N, 3) BGR."""
    x, y, w, h = ROI
    return image[y : y + h, x : x + w].reshape(-1, 3)


# --- Contaminated captures ------------------------------------------------


def _square_for_pct(pct: float, area_px: int) -> int:
    """Side length of a square covering (at least) ``pct`` percent of ``area_px``."""
    return int(math.ceil(math.sqrt(pct / 100.0 * area_px)))


def global_blob(pct: float) -> Rect:
    """Contaminant square covering ~``pct``% of the ROI, outside the critical zone."""
    side = _square_for_pct(pct, ROI_AREA)
    return Rect(x=ROI[0] + 20, y=ROI[1] + 20, w=side, h=side)


def critical_blob(pct: float) -> Rect:
    """Contaminant square covering ~``pct``% of the critical sub-zone."""
    side = _square_for_pct(pct, CRITICAL_AREA)
    return Rect(x=CRITICAL_ZONE[0] + 20, y=CRITICAL_ZONE[1] + 5, w=side, h=side)


def contaminated_capture(
    *,
    global_pct: float = 0.0,
    critical_pct: float = 0.0,
    seed: int = 1,
) -> np.ndarray:
    """Capture with known contaminated-area percentages in ROI / critical zone."""
    rects: list[Rect] = []
    if global_pct > 0:
        rects.append(global_blob(global_pct))
    if critical_pct > 0:
        rects.append(critical_blob(critical_pct))
    return render_frame(seed=seed, contaminant_rects=tuple(rects))


def clean_capture(*, seed: int = 1) -> np.ndarray:
    return render_frame(seed=seed)


# --- NO MEDIBLE fixtures --------------------------------------------------


def capture_without_marker(*, seed: int = 2) -> np.ndarray:
    """Capture in which no ArUco marker can be detected."""
    return render_frame(seed=seed, with_markers=False)


def misaligned_capture(*, shift_px: int = 14, seed: int = 3) -> np.ndarray:
    """Capture whose markers are mutually inconsistent with the reference frame.

    Only the SECOND marker is displaced, so no single homography can map both
    markers' corners onto the reference corners: the least-squares fit leaves a
    re-projection residual above the 2.0 px tolerance.
    """
    placements = tuple(
        (mid, x + (shift_px if idx else 0), y + (shift_px if idx else 0))
        for idx, (mid, x, y) in enumerate(MARKER_PLACEMENTS)
    )
    return render_frame(seed=seed, marker_placements=placements)


def golden_pattern(*, seed: int = 0):
    """A ready-to-use :class:`modules.contaminant.GoldenPattern` for this frame."""
    from modules.contaminant import create_golden_pattern

    return create_golden_pattern(
        golden_pattern_image(seed=seed),
        roi=ROI,
        critical_zone=CRITICAL_ZONE,
    )


def specular_capture(*, coverage: float = 0.60, seed: int = 4) -> np.ndarray:
    """Capture whose ROI is ``coverage`` fraction blown out by specular highlight."""
    x, y, w, h = ROI
    band_h = int(round(h * coverage))
    return render_frame(seed=seed, specular_rects=(Rect(x=x, y=y, w=w, h=band_h),))
