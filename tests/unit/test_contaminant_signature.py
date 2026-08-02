"""Statistical golden-pattern signature.

Spec: Requirement "Statistical Golden Pattern Signature",
scenario "Signature computed from reference capture".
Design: `Module A Pipeline` step 6 and the ADR "ΔE formulation".
"""

from __future__ import annotations

import numpy as np
import pytest

from modules.contaminant import color, delta_e, signature
from tests.unit.fixtures import contaminant as fx

pytestmark = pytest.mark.unit


def _pattern_lab():
    image = fx.golden_pattern_image()
    return color.to_lab(fx.pattern_region_pixels(image).reshape(1, -1, 3))


def test_signature_exposes_mean_lab_per_channel_stats_and_sigma_delta_e():
    sig = signature.compute_signature(_pattern_lab())

    assert len(sig.pattern_mean_lab) == 3
    assert len(sig.channel_means) == 3
    assert len(sig.channel_stds) == 3
    assert isinstance(sig.sigma_delta_e, float)
    assert sig.sigma_delta_e > 0.0


def test_pattern_mean_lab_equals_the_per_channel_means():
    lab = _pattern_lab()

    sig = signature.compute_signature(lab)

    expected = lab.reshape(-1, 3).astype(np.float64).mean(axis=0)
    assert np.allclose(sig.pattern_mean_lab, expected, atol=1e-6)
    assert np.allclose(sig.channel_means, expected, atol=1e-6)


def test_per_channel_stds_are_cielab_standard_deviations():
    lab = _pattern_lab()

    sig = signature.compute_signature(lab)

    expected = lab.reshape(-1, 3).std(axis=0)
    assert np.allclose(sig.channel_stds, expected, atol=1e-4)


def test_sigma_delta_e_is_stdev_of_own_pixels_delta_e_from_mean():
    """sigma_delta_e = std of ΔE2000 distances of the pattern's OWN pixels."""
    lab = _pattern_lab()

    sig = signature.compute_signature(lab)

    distances = delta_e.delta_e_2000(
        lab.reshape(-1, 3), np.asarray(sig.pattern_mean_lab)
    )
    assert sig.sigma_delta_e == pytest.approx(float(distances.std()), abs=1e-6)


def test_sigma_delta_e_is_not_a_per_channel_lab_sigma():
    """Guard against regressing to per-channel Lab sigma (rejected by the ADR)."""
    sig = signature.compute_signature(_pattern_lab())

    for channel_sigma in sig.channel_stds:
        assert sig.sigma_delta_e != pytest.approx(channel_sigma, abs=1e-9)


def test_signature_round_trips_through_a_plain_dict():
    """The signature must be JSON-serialisable for `patterns.signature_json`."""
    sig = signature.compute_signature(_pattern_lab())

    restored = signature.PatternSignature.from_dict(sig.to_dict())

    assert restored == sig


def test_signature_is_immutable_so_it_cannot_be_recomputed_in_place():
    sig = signature.compute_signature(_pattern_lab())

    with pytest.raises(Exception):
        sig.sigma_delta_e = 99.0  # type: ignore[misc]


def test_compute_signature_accepts_flat_pixel_lists():
    lab = _pattern_lab()

    from_image = signature.compute_signature(lab)
    from_flat = signature.compute_signature(lab.reshape(-1, 3))

    assert from_flat == from_image


def test_compute_signature_rejects_empty_input():
    with pytest.raises(ValueError):
        signature.compute_signature(np.empty((0, 3), dtype=np.float32))
