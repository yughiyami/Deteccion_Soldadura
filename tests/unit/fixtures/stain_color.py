"""Synthetic fixtures for the stain colour filter (`modules.stain_color`).

Every image is textured (seeded luminance noise + a little per-channel noise),
never a flat fill: a flat patch would make hue/chroma medians trivially exact and
hide threshold-edge behaviour.

Default frame is 240x320 BGR. ``BOX`` is the stain box used by most tests; the
ring around it is plain steel unless a test paints something there.
"""

from __future__ import annotations

from typing import Iterable, Sequence, Tuple

import cv2
import numpy as np

FRAME_H = 240
FRAME_W = 320

#: Stain box (x1, y1, x2, y2): 100x100 px, ring width = 25 px.
BOX = (110, 70, 210, 170)

#: Steel with a mild cool cast, as a real camera would produce (spread 18).
STEEL_BGR = (115, 123, 133)
#: Near-neutral steel (spread 2): a colour photo with almost no chroma.
NEUTRAL_STEEL_BGR = (126, 127, 128)
#: Pure grey steel for the greyscale cases.
GREY_BGR = (125, 125, 125)
#: Steel under a warm white balance (reddish-orange cast, S ~ 76).
WARM_STEEL_BGR = (95, 115, 135)

ORANGE_RUST_BGR = (30, 90, 180)
DARK_RUST_BGR = (25, 50, 100)
DARK_OIL_BGR = (50, 53, 56)
#: Dark oil with a faint cool tint, for scenes with no steel ring to compare to.
TINTED_DARK_OIL_BGR = (66, 54, 44)


def _texture(shape: Tuple[int, int], rng: np.random.Generator, sigma: float) -> np.ndarray:
    """Spatially correlated luminance noise plus weak per-channel noise."""
    lum = rng.normal(0.0, sigma, shape).astype(np.float32)
    lum = cv2.GaussianBlur(lum, (0, 0), 1.2) * 2.0
    chan = rng.normal(0.0, 1.0, shape + (3,)).astype(np.float32)
    return lum[..., None] + chan


def textured(
    bgr: Sequence[float],
    shape: Tuple[int, int],
    seed: int,
    sigma: float = 3.0,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = np.asarray(bgr, dtype=np.float32)[None, None, :] + _texture(shape, rng, sigma)
    return np.clip(out, 0, 255).astype(np.uint8)


def steel(
    bgr: Sequence[float] = STEEL_BGR,
    seed: int = 0,
    shape: Tuple[int, int] = (FRAME_H, FRAME_W),
) -> np.ndarray:
    return textured(bgr, shape, seed)


def paint(
    image: np.ndarray,
    rect: Sequence[int],
    bgr: Sequence[float],
    seed: int = 1,
) -> np.ndarray:
    """Paint a textured rectangle ``(x1, y1, x2, y2)`` in place and return it."""
    x1, y1, x2, y2 = rect
    image[y1:y2, x1:x2] = textured(bgr, (y2 - y1, x2 - x1), seed)
    return image


def paint_bgr_field(image: np.ndarray, rect: Sequence[int], field: np.ndarray) -> np.ndarray:
    x1, y1, x2, y2 = rect
    image[y1:y2, x1:x2] = np.clip(field, 0, 255).astype(np.uint8)
    return image


def hsv_to_bgr(h: np.ndarray, s: float, v: float, seed: int) -> np.ndarray:
    """Per-pixel OpenCV HSV (H 0-179) to a textured BGR field."""
    rng = np.random.default_rng(seed)
    hsv = np.stack(
        [
            h.astype(np.float32),
            np.full(h.shape, s, np.float32) + rng.normal(0, 6, h.shape),
            np.full(h.shape, v, np.float32) + rng.normal(0, 8, h.shape),
        ],
        axis=-1,
    )
    hsv[..., 0] = np.mod(hsv[..., 0], 180)
    hsv[..., 1:] = np.clip(hsv[..., 1:], 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


def rust_wrap_field(shape: Tuple[int, int], seed: int) -> np.ndarray:
    """Rust whose hue straddles the 179 -> 0 wrap (H in 176-179 and 0-8)."""
    rng = np.random.default_rng(seed)
    hues = rng.choice(np.array([176, 177, 178, 179, 0, 1, 2, 3, 4, 5, 6, 7, 8]), shape)
    return hsv_to_bgr(hues, s=200, v=190, seed=seed + 1)


def film_field(
    shape: Tuple[int, int], band_hues: Iterable[int], seed: int
) -> np.ndarray:
    """Vertical bands of equal width, one saturated hue per band (thin film)."""
    hues = list(band_hues)
    height, width = shape
    edges = np.linspace(0, width, len(hues) + 1).astype(int)
    h = np.zeros(shape, np.float32)
    for hue, left, right in zip(hues, edges[:-1], edges[1:]):
        h[:, left:right] = hue
    h += np.random.default_rng(seed).normal(0, 1.5, shape)
    return hsv_to_bgr(h, s=190, v=190, seed=seed + 1)


#: Bands with a single rust-coloured band (1/6 of the box).
FILM_BANDS = (5, 35, 65, 100, 130, 160)
#: Bands where three of six bands are red/orange: rust fraction ~0.5.
FILM_BANDS_WITH_RED_YELLOW = (3, 10, 18, 60, 100, 140)


def scene(
    base=STEEL_BGR,
    seed: int = 0,
    stain_bgr=None,
    box=BOX,
) -> np.ndarray:
    """Steel frame, optionally with a textured stain filling ``box``."""
    image = steel(base, seed)
    if stain_bgr is not None:
        paint(image, box, stain_bgr, seed=seed + 11)
    return image


def jpeg_roundtrip(image: np.ndarray, quality: int = 60) -> np.ndarray:
    ok, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    assert ok
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def noisy_grey(seed: int = 0, channel_sigma: float = 3.0, quality: int = 95) -> np.ndarray:
    """Greyscale frame whose channels were perturbed independently, then JPEG."""
    grey = steel(GREY_BGR, seed).astype(np.float32)
    rng = np.random.default_rng(seed + 99)
    grey += rng.normal(0, channel_sigma, grey.shape)
    return jpeg_roundtrip(np.clip(grey, 0, 255).astype(np.uint8), quality)
