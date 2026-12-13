"""Thresholds for the stain colour filter.

Every value is PROVISIONAL: the repository holds no real colour photos of rust
or oil, so nothing here was calibrated on the target domain. Each constant is
tagged ``[sourced]`` (taken from a published value) or ``[estimate]``
(engineering judgement). Recalibrate on real captures before trusting a verdict.

HSV values use OpenCV's scale (H 0-179, S/V 0-255); Lab is in CIE units.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Colour gate -------------------------------------------------------------
#: The gate is LOCAL: it reads only the box and its steel ring, never the rest of
#: the frame (a red sticker elsewhere says nothing about a neutral blob). It uses
#: ``max(B,G,R) - min(B,G,R)`` of the Gaussian-smoothed crop: independent
#: per-channel sensor noise inflates the per-pixel spread (sigma 6 reaches ~15 on
#: pure grey) but averages out under the blur, while a real colour survives it.
#: Smoothed grey noise stays under ~4; real rust is far above. [estimate]
COLOR_SPREAD_MIN = 15.0
#: Box + ring: a high percentile, so a small stain on neutral steel is not
#: outvoted by the steel around it. [estimate]
SPREAD_LOCAL_PERCENTILE = 99.0
#: Within the box, no verdict needs less than ~20% chromatic pixels, so the top
#: 20% of the box is what must carry colour. [estimate]
SPREAD_BOX_PERCENTILE = 80.0
#: Image-wide statistic reported as information only (it never decides a
#: verdict). Computed once per request on a strided subsample of at most this
#: many pixels, so a 12 MP frame costs milliseconds instead of seconds. [estimate]
SPREAD_IMAGE_PERCENTILE = 99.0
SPREAD_IMAGE_MAX_PIXELS = 1_000_000

# --- Pixel budgets -----------------------------------------------------------
MIN_BOX_PIXELS = 150  # [estimate] (brief)
MIN_RING_PIXELS = 200  # [estimate] (brief)

# --- Steel reference ring ------------------------------------------------------
RING_WIDTH_FRACTION = 0.25  # of the box's short side. [estimate]
RING_MIN_WIDTH_PX = 4  # [estimate]

# --- Rust --------------------------------------------------------------------
#: S/V floors and the red end (H 0-11, 175-179) come from a published corrosion
#: colour study (docs/investigacion_fase2.md); widening to H 25 is inferred from
#: the Munsell hues of goethite and lepidocrocite (Scheinost & Schwertmann 1999).
#: [sourced + inferred]
RUST_HUE_MAX = 25
RUST_HUE_WRAP_MIN = 175
RUST_SATURATION_MIN = 50
RUST_VALUE_MIN = 50
#: Pixel chroma must beat the ring's by this much, so a warm white balance or
#: brownish steel is not called rust. [estimate]
RUST_CHROMA_MARGIN = 6.0
#: Lab hue-angle window. The brief said roughly 25-85; 20-90 keeps the whole
#: HSV window alive (H 175-179 maps to ~21-31 deg, H 18-22 to ~75-90 deg). [estimate]
RUST_LAB_HUE_MIN_DEG = 20.0
RUST_LAB_HUE_MAX_DEG = 90.0
RUST_FRACTION_MIN = 0.25  # share of valid box pixels. [estimate]

# --- Oil: iridescent film ------------------------------------------------------
#: Gaussian sigma (px) applied before reading film hues. [estimate]
IRIDESCENT_BLUR_SIGMA = 2.0
#: Absolute Lab chroma a smoothed pixel needs to count as film colour. [estimate]
IRIDESCENT_CHROMA_MIN = 12.0
IRIDESCENT_MIN_PIXELS = 40  # [estimate]
IRIDESCENT_MIN_SHARE = 0.20  # saturated pixels / valid box pixels. [estimate]
IRIDESCENT_HUE_VARIANCE_MIN = 0.5  # circular variance 1-R. [estimate]
HUE_SECTORS = 6
IRIDESCENT_MIN_SECTORS = 4  # sectors holding the share below. [estimate]
IRIDESCENT_SECTOR_SHARE = 0.10  # [estimate]

# --- Oil: dark film ------------------------------------------------------------
DARK_DELTA_L_MIN = 10.0  # box median L* at least this far below the ring. [estimate]
DARK_CHROMA_MAX = 15.0  # median chroma. [estimate]
DARK_RUST_FRACTION_MAX = 0.10  # [estimate]


@dataclass(frozen=True)
class StainColorConfig:
    color_spread_min: float = COLOR_SPREAD_MIN
    spread_local_percentile: float = SPREAD_LOCAL_PERCENTILE
    spread_box_percentile: float = SPREAD_BOX_PERCENTILE
    spread_image_percentile: float = SPREAD_IMAGE_PERCENTILE
    spread_image_max_pixels: int = SPREAD_IMAGE_MAX_PIXELS
    min_box_pixels: int = MIN_BOX_PIXELS
    min_ring_pixels: int = MIN_RING_PIXELS
    ring_width_fraction: float = RING_WIDTH_FRACTION
    ring_min_width_px: int = RING_MIN_WIDTH_PX
    rust_hue_max: int = RUST_HUE_MAX
    rust_hue_wrap_min: int = RUST_HUE_WRAP_MIN
    rust_saturation_min: int = RUST_SATURATION_MIN
    rust_value_min: int = RUST_VALUE_MIN
    rust_chroma_margin: float = RUST_CHROMA_MARGIN
    rust_lab_hue_min_deg: float = RUST_LAB_HUE_MIN_DEG
    rust_lab_hue_max_deg: float = RUST_LAB_HUE_MAX_DEG
    rust_fraction_min: float = RUST_FRACTION_MIN
    iridescent_blur_sigma: float = IRIDESCENT_BLUR_SIGMA
    iridescent_chroma_min: float = IRIDESCENT_CHROMA_MIN
    iridescent_min_pixels: int = IRIDESCENT_MIN_PIXELS
    iridescent_min_share: float = IRIDESCENT_MIN_SHARE
    iridescent_hue_variance_min: float = IRIDESCENT_HUE_VARIANCE_MIN
    hue_sectors: int = HUE_SECTORS
    iridescent_min_sectors: int = IRIDESCENT_MIN_SECTORS
    iridescent_sector_share: float = IRIDESCENT_SECTOR_SHARE
    dark_delta_l_min: float = DARK_DELTA_L_MIN
    dark_chroma_max: float = DARK_CHROMA_MAX
    dark_rust_fraction_max: float = DARK_RUST_FRACTION_MAX


DEFAULT_CONFIG = StainColorConfig()
