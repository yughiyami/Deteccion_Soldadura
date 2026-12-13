"""Pixel analysis behind :func:`analyze`. Pure: no I/O, no FastAPI."""

from __future__ import annotations

import math
from typing import Iterable, Optional, Sequence, Tuple

import cv2
import numpy as np

from modules.contaminant import color

from .config import DEFAULT_CONFIG, StainColorConfig
from .result import (
    CAUSE_BAD_BOX,
    CAUSE_FEW_PIXELS,
    CAUSE_NO_COLOR,
    CAUSE_NO_REFERENCE,
    CAVEAT_IRIDESCENT,
    CAVEAT_MAGNETITE,
    CAVEAT_NO_REFERENCE,
    CAVEAT_PROVISIONAL,
    PATTERN_DARK,
    PATTERN_IRIDESCENT,
    StainColorMetrics,
    StainColorResult,
    Verdict,
    inconclusive,
)

IntBox = Tuple[int, int, int, int]


def clip_box(box, width: int, height: int) -> Optional[IntBox]:
    """Sanitise ``(x1, y1, x2, y2)`` into an in-image integer box, or ``None``.

    Accepts floats, swapped corners and out-of-range values; returns ``None``
    for anything non-finite, malformed or empty after clipping. Never raises.
    """
    try:
        x1, y1, x2, y2 = (float(v) for v in box)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
        return None
    left, right = sorted((min(max(x1, 0.0), width), min(max(x2, 0.0), width)))
    top, bottom = sorted((min(max(y1, 0.0), height), min(max(y2, 0.0), height)))
    ix1, iy1, ix2, iy2 = (
        int(math.floor(left)),
        int(math.floor(top)),
        int(math.ceil(right)),
        int(math.ceil(bottom)),
    )
    if ix2 - ix1 < 1 or iy2 - iy1 < 1:
        return None
    return ix1, iy1, ix2, iy2


def image_color_spread(
    image_bgr: np.ndarray, config: StainColorConfig = DEFAULT_CONFIG
) -> float:
    """High percentile of ``max-min(B,G,R)`` over the whole frame, on a stride.

    Information only (reported as ``color_spread_image``; it never decides a
    verdict). Subsampled to ``config.spread_image_max_pixels`` so it costs
    milliseconds on a 12 MP frame; compute it once per request and hand it to
    :func:`analyze` through ``image_spread``. 2-D arrays carry no colour: 0.0.
    """
    image = np.asarray(image_bgr)
    if image.ndim != 3 or image.shape[2] != 3:
        return 0.0
    stride = max(1, math.ceil(math.sqrt(image.shape[0] * image.shape[1] / config.spread_image_max_pixels)))
    sample = image[::stride, ::stride]
    return float(np.percentile(_spread(sample), config.spread_image_percentile))


def _spread(bgr: np.ndarray) -> np.ndarray:
    """Per-pixel ``max(B,G,R) - min(B,G,R)``."""
    return bgr.max(axis=2) - bgr.min(axis=2)


def _circular_hue_variance(hue_cv: np.ndarray) -> float:
    """``1 - R`` over hues; OpenCV H (0-179) covers 360 deg, so double it."""
    theta = hue_cv.astype(np.float64) * (math.pi / 90.0)
    return float(1.0 - math.hypot(np.cos(theta).mean(), np.sin(theta).mean()))


def _populated_sectors(hue_cv: np.ndarray, config: StainColorConfig) -> int:
    """Hue sectors holding a meaningful share, whatever the grid origin.

    A band sitting on a sector edge is split in two and can miss the share in
    both halves, so the half-sector-shifted grid is tried as well.
    """
    width = 180.0 / config.hue_sectors
    best = 0
    for offset in (0.0, width / 2.0):
        sector = (((hue_cv.astype(np.float64) + offset) % 180.0) // width).astype(int)
        shares = np.bincount(sector, minlength=config.hue_sectors) / hue_cv.size
        best = max(best, int((shares >= config.iridescent_sector_share).sum()))
    return best


def _ring_reference(
    lab: np.ndarray,
    spec: np.ndarray,
    box: IntBox,
    crop: IntBox,
    exclude: Sequence[IntBox],
    config: StainColorConfig,
) -> Tuple[Optional[float], Optional[float]]:
    """Median L* and median chroma of the steel ring, or ``(None, None)``."""
    ex1, ey1, ex2, ey2 = crop
    ring = np.ones(lab.shape[:2], dtype=bool)
    ring[box[1] - ey1 : box[3] - ey1, box[0] - ex1 : box[2] - ex1] = False
    for x1, y1, x2, y2 in exclude:
        ring[
            max(y1 - ey1, 0) : max(y2 - ey1, 0), max(x1 - ex1, 0) : max(x2 - ex1, 0)
        ] = False
    ring &= ~spec
    if int(ring.sum()) < config.min_ring_pixels:
        return None, None
    return float(np.median(lab[..., 0][ring])), float(np.median(color.chroma(lab)[ring]))


def _no_evidence_cause(
    rust_fraction: float,
    delta_l: Optional[float],
    median_chroma: float,
    config: StainColorConfig,
) -> str:
    parts = [
        f"píxeles rojizos {rust_fraction:.0%} (mínimo {config.rust_fraction_min:.0%})",
        "sin patrón iridiscente",
    ]
    if delta_l is None:
        parts.append("sin referencia para medir oscurecimiento")
    elif -delta_l < config.dark_delta_l_min:
        parts.append(
            f"oscurecimiento {max(-delta_l, 0.0):.1f} L* (mínimo {config.dark_delta_l_min:.0f})"
        )
    elif median_chroma >= config.dark_chroma_max:
        parts.append(
            f"croma {median_chroma:.1f} demasiado alto para aceite oscuro "
            f"(máximo {config.dark_chroma_max:.0f})"
        )
    return "Evidencia de color insuficiente: " + "; ".join(parts) + "."


def analyze(
    image_bgr: np.ndarray,
    bbox_xyxy: Sequence[float],
    *,
    exclude_boxes: Iterable[Sequence[float]] = (),
    config: StainColorConfig = DEFAULT_CONFIG,
    image_spread: Optional[float] = None,
) -> StainColorResult:
    """Classify the stain inside ``bbox_xyxy`` as OXIDO, ACEITE or NO CONCLUYENTE.

    ``exclude_boxes`` are other detections: their pixels never feed the steel
    reference ring. ``image_spread`` is the precomputed
    :func:`image_color_spread` of this very image: information only, computed
    here when absent or not finite, so a lone call is always correct. Raises
    ``ValueError`` only for an unsupported image array; bad boxes yield NO
    CONCLUYENTE.
    """
    image = np.asarray(image_bgr)
    if image.dtype != np.uint8:
        raise ValueError("image_bgr must be an 8-bit array")
    if image.ndim == 2 or (image.ndim == 3 and image.shape[2] == 1):
        return inconclusive(CAUSE_NO_COLOR)
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("image_bgr must be HxWx3 (BGR)")

    height, width = image.shape[:2]
    box = clip_box(bbox_xyxy, width, height)
    if box is None:
        return inconclusive(CAUSE_BAD_BOX)
    bx1, by1, bx2, by2 = box

    # 1. Crop the box plus its ring: the only pixels this verdict may look at.
    short_side = min(bx2 - bx1, by2 - by1)
    ring_width = max(
        config.ring_min_width_px, int(round(config.ring_width_fraction * short_side))
    )
    crop = (
        max(bx1 - ring_width, 0),
        max(by1 - ring_width, 0),
        min(bx2 + ring_width, width),
        min(by2 + ring_width, height),
    )
    patch = np.ascontiguousarray(image[crop[1] : crop[3], crop[0] : crop[2]])
    inner = (
        slice(by1 - crop[1], by2 - crop[1]),
        slice(bx1 - crop[0], bx2 - crop[0]),
    )

    # 2. Colour gate, LOCAL and noise-robust: the spread of the smoothed crop, so
    # independent channel noise (which averages out) is not mistaken for colour
    # and a coloured object elsewhere in the frame is never evidence here.
    smooth = cv2.GaussianBlur(patch, (0, 0), config.iridescent_blur_sigma)
    smooth_spread = _spread(smooth)
    spread_local = float(np.percentile(smooth_spread, config.spread_local_percentile))
    spread_box = float(np.percentile(smooth_spread[inner], config.spread_box_percentile))
    if image_spread is None or not math.isfinite(image_spread):
        image_spread = image_color_spread(image, config)
    gate = dict(
        color_spread_image=image_spread,
        color_spread_box=spread_box,
        color_spread_local=spread_local,
    )
    if max(spread_local, spread_box) < config.color_spread_min:
        return inconclusive(CAUSE_NO_COLOR, StainColorMetrics.build(**gate))

    # 3. Convert only the box plus its ring.
    lab = color.to_lab(patch)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    spec = color.specular_mask(lab)
    exclude = [b for b in (clip_box(e, width, height) for e in _iter(exclude_boxes)) if b]

    ref_l, ref_chroma = _ring_reference(lab, spec, box, crop, exclude, config)
    has_ref = ref_l is not None

    # 4. Specular pixels leave every box statistic; dark pixels stay in the
    # lightness/chroma statistics (thick oil IS dark) and fall out of the hue
    # statistics through the S/V floors below.
    valid = ~spec[inner]
    n_valid = int(valid.sum())
    if n_valid < config.min_box_pixels:
        return inconclusive(
            CAUSE_FEW_PIXELS.format(minimum=config.min_box_pixels),
            StainColorMetrics.build(
                valid_pixels=n_valid, reference_available=has_ref, **gate
            ),
        )

    lab_b, hsv_b = lab[inner], hsv[inner]
    chroma_b = color.chroma(lab_b)
    hue, sat, val = hsv_b[..., 0], hsv_b[..., 1], hsv_b[..., 2]

    median_chroma = float(np.median(chroma_b[valid]))
    delta_l = float(np.median(lab_b[..., 0][valid])) - ref_l if has_ref else None
    delta_chroma = median_chroma - ref_chroma if has_ref else None

    # 5. Rust pixels.
    lab_hue = np.degrees(np.arctan2(lab_b[..., 2], lab_b[..., 1]))
    rust = (
        valid
        & ((hue <= config.rust_hue_max) | (hue >= config.rust_hue_wrap_min))
        & (sat >= config.rust_saturation_min)
        & (val >= config.rust_value_min)
        & (lab_hue >= config.rust_lab_hue_min_deg)
        & (lab_hue <= config.rust_lab_hue_max_deg)
    )
    if has_ref:
        rust &= chroma_b > ref_chroma + config.rust_chroma_margin
    rust_fraction = float(rust.sum()) / n_valid

    # 6. Iridescence evidence: saturated pixels spread over many hues.
    # Measured on the smoothed patch with an absolute Lab-chroma floor: sensor noise
    # on dark steel has high HSV saturation and random hue, a real film does not
    # lose its colour when averaged over a few pixels.
    film_hue = cv2.cvtColor(smooth, cv2.COLOR_BGR2HSV)[inner][..., 0]
    saturated = valid & (
        color.chroma(color.to_lab(smooth))[inner] >= config.iridescent_chroma_min
    )
    n_sat = int(saturated.sum())
    hue_variance = _circular_hue_variance(film_hue[saturated]) if n_sat else None
    iridescent = False
    if n_sat >= config.iridescent_min_pixels and n_sat >= (
        config.iridescent_min_share * n_valid
    ):
        populated = _populated_sectors(film_hue[saturated], config)
        iridescent = (
            hue_variance > config.iridescent_hue_variance_min
            and populated >= config.iridescent_min_sectors
        )

    metrics = StainColorMetrics.build(
        rust_fraction=rust_fraction,
        delta_l=delta_l,
        delta_chroma=delta_chroma,
        median_chroma=median_chroma,
        hue_variance=hue_variance,
        valid_pixels=n_valid,
        reference_available=has_ref,
        **gate,
    )

    # Precedence: iridescence BEFORE rust. A thin film shows red/yellow bands
    # that can alone exceed the rust fraction, but a rainbow (circular hue
    # variance > 0.5 over >= 3 sectors) cannot come from rust, whose pixels
    # live in at most two adjacent sectors (H 0-25 plus the 172-179 wrap).
    # The variance bound is self-limiting: if rust dominates the saturated
    # pixels (>= 75%), variance stays below 0.5 and OXIDO wins.
    if iridescent:
        return StainColorResult(
            Verdict.ACEITE, None, CAVEAT_IRIDESCENT, PATTERN_IRIDESCENT, metrics
        )
    if rust_fraction >= config.rust_fraction_min:
        caveat = CAVEAT_PROVISIONAL if has_ref else CAVEAT_NO_REFERENCE
        return StainColorResult(Verdict.OXIDO, None, caveat, None, metrics)

    dark_candidate = (
        median_chroma < config.dark_chroma_max
        and rust_fraction < config.dark_rust_fraction_max
    )
    if dark_candidate and not has_ref:
        return inconclusive(
            CAUSE_NO_REFERENCE.format(minimum=config.min_ring_pixels), metrics
        )
    if dark_candidate and -delta_l >= config.dark_delta_l_min:
        return StainColorResult(
            Verdict.ACEITE, None, CAVEAT_MAGNETITE, PATTERN_DARK, metrics
        )

    return inconclusive(
        _no_evidence_cause(rust_fraction, delta_l, median_chroma, config), metrics
    )


def _iter(boxes) -> list:
    """Tolerate ``None`` / non-iterables for ``exclude_boxes``."""
    try:
        return list(boxes)
    except TypeError:
        return []
