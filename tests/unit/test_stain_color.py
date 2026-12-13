"""Stain colour filter: RUST (OXIDO) / OIL (ACEITE) / NO CONCLUYENTE.

All images are synthetic and textured (see `tests/unit/fixtures/stain_color.py`).
Thresholds are provisional engineering estimates, so these tests pin BEHAVIOUR
(which verdict for which kind of scene), not exact metric values.
"""

from __future__ import annotations

import dataclasses
import json
import math

import numpy as np
import pytest

from modules.stain_color import (
    DEFAULT_CONFIG,
    StainColorResult,
    Verdict,
    analysis as analysis_module,
    analyze,
    image_color_spread,
)
from tests.unit.fixtures import stain_color as fx

pytestmark = pytest.mark.unit


def _film_scene(bands, seed=3, base=fx.STEEL_BGR):
    image = fx.steel(base, seed)
    x1, y1, x2, y2 = fx.BOX
    field = fx.film_field((y2 - y1, x2 - x1), bands, seed)
    return fx.paint_bgr_field(image, fx.BOX, field)


# --- Rust ------------------------------------------------------------------


def test_orange_rust_is_oxido():
    result = analyze(fx.scene(stain_bgr=fx.ORANGE_RUST_BGR), fx.BOX)

    assert result.verdict == Verdict.OXIDO
    assert result.cause is None
    assert result.metrics.rust_fraction >= 0.9
    assert result.metrics.reference_available is True


def test_dark_brown_rust_is_oxido_not_oil():
    result = analyze(fx.scene(stain_bgr=fx.DARK_RUST_BGR), fx.BOX)

    assert result.verdict == Verdict.OXIDO
    assert result.metrics.delta_l < -10  # dark, yet chromatic enough to be rust


def test_rust_hue_wraps_around_zero():
    image = fx.steel(fx.STEEL_BGR, 4)
    x1, y1, x2, y2 = fx.BOX
    fx.paint_bgr_field(image, fx.BOX, fx.rust_wrap_field((y2 - y1, x2 - x1), 4))

    result = analyze(image, fx.BOX)

    assert result.verdict == Verdict.OXIDO
    # Circular statistics: hues 176..179 and 0..8 are one tight cluster.
    assert result.metrics.hue_variance < 0.1


def test_small_rust_stain_on_neutral_steel_is_not_rejected_by_the_colour_gate():
    """A median over the whole image would call this greyscale."""
    image = fx.steel(fx.NEUTRAL_STEEL_BGR, 5)
    stain = (140, 90, 180, 120)  # 40x30 = 1.6% of the frame
    fx.paint(image, stain, fx.ORANGE_RUST_BGR, seed=6)
    box = (130, 80, 190, 130)  # the stain is ~40% of the box

    result = analyze(image, box)

    assert float(np.median(image.max(axis=2).astype(int) - image.min(axis=2))) < 5
    assert result.verdict == Verdict.OXIDO


def test_rust_is_decided_without_a_ring_from_absolute_hue():
    image = fx.scene(stain_bgr=fx.ORANGE_RUST_BGR, box=(0, 0, fx.FRAME_W, fx.FRAME_H))

    result = analyze(image, (0, 0, fx.FRAME_W, fx.FRAME_H))

    assert result.metrics.reference_available is False
    assert result.verdict == Verdict.OXIDO
    assert result.metrics.delta_l is None and result.metrics.delta_chroma is None
    assert "referencia" in (result.caveat or "").lower()


def test_warm_white_balance_on_clean_steel_is_not_oxido():
    result = analyze(fx.scene(base=fx.WARM_STEEL_BGR), fx.BOX)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert result.metrics.rust_fraction < 0.1
    assert result.cause


def test_rust_box_at_the_image_edge_does_not_raise():
    box = (0, 60, 70, 140)
    image = fx.steel(fx.STEEL_BGR, 7)
    fx.paint(image, box, fx.ORANGE_RUST_BGR, seed=8)

    result = analyze(image, box)

    assert result.verdict == Verdict.OXIDO
    assert result.metrics.reference_available is True  # ring on the open sides


# --- Oil -------------------------------------------------------------------


def test_thick_dark_oil_is_aceite_oscuro_with_the_magnetite_caveat():
    result = analyze(fx.scene(stain_bgr=fx.DARK_OIL_BGR), fx.BOX)

    assert result.verdict == Verdict.ACEITE
    assert result.pattern == "oscuro"
    assert result.metrics.delta_l <= -10
    assert result.metrics.median_chroma < 15
    assert "magnetita" in result.caveat.lower()


def test_dark_oil_still_counts_when_part_of_the_box_is_glare():
    image = fx.scene(stain_bgr=fx.DARK_OIL_BGR)
    fx.paint(image, (120, 80, 160, 110), (252, 252, 252), seed=9)

    result = analyze(image, fx.BOX)

    assert result.verdict == Verdict.ACEITE
    assert result.metrics.valid_pixels < 100 * 100 - 40 * 30 + 1


def test_dark_oil_without_a_ring_is_inconclusive_and_says_why():
    box = (0, 0, fx.FRAME_W, fx.FRAME_H)
    image = fx.scene(stain_bgr=fx.TINTED_DARK_OIL_BGR, box=box)

    result = analyze(image, box)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert "referencia" in result.cause.lower()


def test_iridescent_film_is_aceite_iridiscente():
    result = analyze(_film_scene(fx.FILM_BANDS), fx.BOX)

    assert result.verdict == Verdict.ACEITE
    assert result.pattern == "iridiscente"
    assert result.metrics.hue_variance > 0.5
    assert result.metrics.rust_fraction < DEFAULT_CONFIG.rust_fraction_min


def test_iridescence_takes_precedence_over_rust_when_bands_are_red_and_yellow():
    """Half the film is rust-coloured, but a rainbow is not a single-hue stain."""
    result = analyze(_film_scene(fx.FILM_BANDS_WITH_RED_YELLOW), fx.BOX)

    assert result.metrics.rust_fraction >= DEFAULT_CONFIG.rust_fraction_min
    assert result.verdict == Verdict.ACEITE
    assert result.pattern == "iridiscente"


def test_single_hue_rust_never_reads_as_iridescent():
    result = analyze(fx.scene(stain_bgr=fx.ORANGE_RUST_BGR), fx.BOX)

    assert result.pattern is None
    assert result.metrics.hue_variance < 0.1


def test_adjacent_detection_contaminating_the_ring_is_excluded():
    image = fx.scene(stain_bgr=fx.DARK_OIL_BGR)
    left = (60, 30, 110, 200)
    right = (210, 30, 260, 200)
    fx.paint(image, left, fx.DARK_OIL_BGR, seed=21)
    fx.paint(image, right, fx.DARK_OIL_BGR, seed=22)

    contaminated = analyze(image, fx.BOX)
    corrected = analyze(image, fx.BOX, exclude_boxes=[left, right])

    assert contaminated.verdict == Verdict.NO_CONCLUYENTE  # reference is dark too
    assert corrected.verdict == Verdict.ACEITE
    assert corrected.metrics.delta_l < contaminated.metrics.delta_l


def test_garbage_exclude_boxes_are_ignored():
    image = fx.scene(stain_bgr=fx.DARK_OIL_BGR)

    result = analyze(
        image, fx.BOX, exclude_boxes=[(float("nan"), 0, 1, 1), (1, 2, 3), "x", None]
    )

    assert result.verdict == Verdict.ACEITE


# --- Clean steel, glare ------------------------------------------------------


def test_clean_steel_is_not_concluyente_and_names_the_missing_evidence():
    result = analyze(fx.scene(), fx.BOX)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert result.cause
    assert result.pattern is None


def test_specular_glare_alone_is_not_a_verdict():
    image = fx.scene()
    fx.paint(image, (110, 70, 190, 150), (252, 252, 252), seed=12)

    result = analyze(image, fx.BOX)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert result.metrics.valid_pixels < 100 * 100 * 0.5


def test_box_that_is_almost_all_glare_is_inconclusive_for_lack_of_pixels():
    image = fx.scene()
    fx.paint(image, (105, 65, 215, 175), (252, 252, 252), seed=13)

    result = analyze(image, fx.BOX)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert result.metrics.valid_pixels < DEFAULT_CONFIG.min_box_pixels
    assert "píxeles" in result.cause


# --- Colour gate -----------------------------------------------------------


def test_greyscale_image_is_inconclusive_and_names_the_missing_colour():
    image = fx.scene(base=fx.GREY_BGR, stain_bgr=(60, 60, 60))

    result = analyze(image, fx.BOX)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert "color" in result.cause.lower()


def test_greyscale_with_jpeg_noise_is_still_greyscale():
    image = fx.noisy_grey(seed=2)
    fx.paint(image, fx.BOX, (60, 60, 60), seed=3)
    image = fx.jpeg_roundtrip(image, 90)
    spread = image.max(axis=2).astype(int) - image.min(axis=2)
    assert np.percentile(spread, 99) >= 4  # the noise really survived the JPEG

    result = analyze(image, fx.BOX)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert "color" in result.cause.lower()
    assert result.metrics.color_spread_local < DEFAULT_CONFIG.color_spread_min


def test_two_dimensional_array_is_greyscale_not_an_error():
    result = analyze(fx.scene(base=fx.GREY_BGR)[..., 0], fx.BOX)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert "color" in result.cause.lower()


def test_unsupported_image_dtype_raises():
    with pytest.raises(ValueError):
        analyze(np.zeros((10, 10, 3), dtype=np.float32), (0, 0, 5, 5))


# --- Box handling ----------------------------------------------------------


@pytest.mark.parametrize(
    "box",
    [
        (10, 10, 10, 10),
        (-100, -100, -50, -50),
        (500, 500, 600, 600),
        (float("nan"), 0, 50, 50),
        (0, 0, float("inf"), 50),
        (0, 0, float("-inf"), float("nan")),
        (1, 2, 3),
        None,
        "box",
    ],
)
def test_degenerate_or_garbage_boxes_are_inconclusive_and_never_raise(box):
    result = analyze(fx.scene(stain_bgr=fx.ORANGE_RUST_BGR), box)

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert result.cause


def test_tiny_box_has_too_few_pixels():
    result = analyze(fx.scene(stain_bgr=fx.ORANGE_RUST_BGR), (120, 80, 130, 90))

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert result.metrics.valid_pixels == 100
    assert "píxeles" in result.cause


def test_float_swapped_and_oversized_boxes_are_clipped():
    image = fx.scene(stain_bgr=fx.ORANGE_RUST_BGR)

    floaty = analyze(image, (110.4, 70.6, 209.7, 169.2))
    swapped = analyze(image, (210, 170, 110, 70))
    oversized = analyze(image, (-1e9, -1e9, 1e9, 1e9))

    assert floaty.verdict == Verdict.OXIDO
    assert swapped.verdict == Verdict.OXIDO
    assert oversized.metrics.valid_pixels > 0  # clipped to the frame, no overflow


# --- Contract ----------------------------------------------------------------


def test_result_is_frozen_and_json_safe_for_every_branch():
    scenes = [
        analyze(fx.scene(stain_bgr=fx.ORANGE_RUST_BGR), fx.BOX),
        analyze(fx.scene(stain_bgr=fx.DARK_OIL_BGR), fx.BOX),
        analyze(fx.scene(base=fx.GREY_BGR), fx.BOX),
        analyze(fx.scene(), (float("nan"), 0, 5, 5)),
    ]
    for result in scenes:
        assert isinstance(result, StainColorResult)
        with pytest.raises(dataclasses.FrozenInstanceError):
            result.verdict = "x"
        payload = result.to_dict()
        json.dumps(payload, allow_nan=False)  # raises on NaN / inf
        for value in payload["metrics"].values():
            assert value is None or isinstance(value, (bool, int)) or math.isfinite(value)


def test_verdict_vocabulary_and_defaults_match_the_brief():
    assert (Verdict.OXIDO, Verdict.ACEITE, Verdict.NO_CONCLUYENTE) == (
        "OXIDO",
        "ACEITE",
        "NO CONCLUYENTE",
    )
    assert DEFAULT_CONFIG.min_box_pixels == 150
    assert DEFAULT_CONFIG.min_ring_pixels == 200
    assert DEFAULT_CONFIG.rust_fraction_min == 0.25


def test_no_conclusive_verdict_always_has_a_cause():
    for image, box in [
        (fx.scene(), fx.BOX),
        (fx.scene(base=fx.GREY_BGR), fx.BOX),
        (fx.scene(), (0, 0, 0, 0)),
    ]:
        result = analyze(image, box)
        assert result.verdict == Verdict.NO_CONCLUYENTE
        assert result.cause


def test_input_image_is_not_mutated():
    image = fx.scene(stain_bgr=fx.DARK_OIL_BGR)
    before = image.copy()

    analyze(image, fx.BOX)

    assert np.array_equal(image, before)


# --- Regressions found on real photos and noise sweeps -----------------------


@pytest.mark.parametrize("level", [40, 60, 90, 130])
def test_independent_channel_noise_on_neutral_steel_is_not_an_oil_film(level):
    """High HSV saturation with random hue is sensor noise, not iridescence."""
    noise = np.random.default_rng(level).normal(0, 10, (400, 400, 3))
    image = np.clip(level + noise, 0, 255).astype(np.uint8)

    assert analyze(image, (120, 120, 280, 280)).verdict != Verdict.ACEITE


def test_painted_surface_with_a_rust_patch_is_not_an_oil_film():
    """Two or three colour clusters (teal paint, cream, rust) are not a rainbow."""
    result = analyze(_film_scene((95, 95, 95, 40, 8, 8)), fx.BOX)

    assert result.pattern != "iridiscente"


def test_a_film_band_on_a_sector_edge_still_counts():
    """The sector grid origin must not decide the verdict."""
    for shift in range(0, 30, 5):
        bands = tuple((hue + shift) % 180 for hue in (35, 65, 95, 125, 155))
        assert analyze(_film_scene(bands), fx.BOX).pattern == "iridiscente", shift


def test_iridescent_caveat_names_heat_tint():
    """Temper colours beside a bead are optically the same as a thin film."""
    assert "revenido" in analyze(_film_scene(fx.FILM_BANDS), fx.BOX).caveat


# --- Review fixes: local colour gate, subsampled image statistic, hue wrap -----


def _grey_noise(shape, level=140, sigma=5.0, seed=0):
    """Neutral steel with independent per-channel noise and NO JPEG round trip."""
    rng = np.random.default_rng(seed)
    return np.clip(level + rng.normal(0, sigma, shape + (3,)), 0, 255).astype(np.uint8)


def _dark_blob(image, rect, level=70, sigma=0.0, seed=1):
    x1, y1, x2, y2 = rect
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, sigma, (y2 - y1, x2 - x1, 3)) if sigma else 0.0
    image[y1:y2, x1:x2] = np.clip(level + noise, 0, 255).astype(np.uint8)
    return image


def test_a_coloured_object_elsewhere_in_the_frame_does_not_open_the_gate():
    """A red sticker in the corner is not colour evidence about a neutral blob."""
    image = _grey_noise((600, 800), sigma=2.0)
    _dark_blob(image, (300, 200, 400, 300))
    image[10:110, 10:110] = (0, 0, 200)  # ~2 % of the frame, saturated red

    result = analyze(image, (300, 200, 400, 300))

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert "color" in result.cause.lower()
    # The sticker is still reported, but as information: it did not decide anything.
    assert result.metrics.color_spread_image >= DEFAULT_CONFIG.color_spread_min


@pytest.mark.parametrize("sigma", [4.0, 5.0, 6.0])
def test_independent_channel_noise_on_grey_steel_is_not_colour(sigma):
    """Un-JPEG'd per-channel noise inflates max-min per pixel; it carries no hue."""
    image = _grey_noise((600, 800), sigma=sigma)
    _dark_blob(image, (300, 200, 400, 300), sigma=sigma)

    result = analyze(image, (300, 200, 400, 300))

    assert result.verdict == Verdict.NO_CONCLUYENTE
    assert "color" in result.cause.lower()
    assert result.metrics.color_spread_box < DEFAULT_CONFIG.color_spread_min


def test_the_gate_reads_the_ring_so_a_dark_blob_on_coloured_steel_is_judged():
    """Colour in the box's own surroundings keeps the verdict available."""
    result = analyze(fx.scene(base=fx.STEEL_BGR, stain_bgr=fx.DARK_OIL_BGR), fx.BOX)

    assert result.verdict == Verdict.ACEITE
    assert result.metrics.color_spread_local >= DEFAULT_CONFIG.color_spread_min


def test_rust_hue_wrap_starts_at_the_documented_h175():
    assert DEFAULT_CONFIG.rust_hue_wrap_min == 175
    assert DEFAULT_CONFIG.rust_hue_max == 25  # documented inference, unchanged


@pytest.mark.parametrize("hue,is_rust", [(172, False), (173, False), (174, False), (175, True)])
def test_pixels_just_below_h175_are_not_counted_as_rust(hue, is_rust):
    image = fx.steel(fx.STEEL_BGR, 4)
    x1, y1, x2, y2 = fx.BOX
    hues = np.full((y2 - y1, x2 - x1), hue, np.float32)
    fx.paint_bgr_field(image, fx.BOX, fx.hsv_to_bgr(hues, s=200, v=190, seed=5))

    result = analyze(image, fx.BOX)

    assert (result.metrics.rust_fraction > 0.5) is is_rust


def _big_image(height=3000, width=4000):
    rng = np.random.default_rng(7)
    image = rng.integers(130, 150, (height, width, 3), dtype=np.uint8)
    image[..., 0] -= 8  # a mild cool cast so the frame has colour
    return image


def test_image_colour_statistic_is_a_strided_subsample_of_the_frame():
    image = _big_image(1200, 1600)

    full = float(np.percentile(image.max(axis=2) - image.min(axis=2), 99.0))
    sampled = image_color_spread(image)

    assert abs(sampled - full) <= 2.0
    assert image_color_spread(image[..., 0]) == 0.0  # 2-D arrays carry no colour


def test_precomputed_image_statistic_gives_identical_results_and_is_not_recomputed(
    monkeypatch,
):
    image = fx.scene(stain_bgr=fx.ORANGE_RUST_BGR)
    alone = analyze(image, fx.BOX)

    calls = []
    original = analysis_module.image_color_spread
    monkeypatch.setattr(
        analysis_module,
        "image_color_spread",
        lambda *a, **k: calls.append(1) or original(*a, **k),
    )
    precomputed = analyze(image, fx.BOX, image_spread=image_color_spread(image))

    assert precomputed == alone
    assert calls == []  # the supplied value was used as is


def test_non_finite_precomputed_statistic_falls_back_to_computing_it():
    image = fx.scene(stain_bgr=fx.ORANGE_RUST_BGR)

    result = analyze(image, fx.BOX, image_spread=float("nan"))

    assert result == analyze(image, fx.BOX)
