"""CIEDE2000 and the scalar deviance rule.

Spec: Requirement "Global Contaminated-Area Rule (AWS D1.1)".
Design: ADR "ΔE formulation" — a SINGLE perceptual scalar compared against
``k * sigma_delta_e``; never three independent per-channel Lab bands.
"""

from __future__ import annotations

import numpy as np
import pytest

from modules.contaminant import delta_e

pytestmark = pytest.mark.unit


# Reference pairs from Sharma, Wu & Dalal (2005), "The CIEDE2000 Color-Difference
# Formula: Implementation Notes, Supplementary Test Data and Mathematical
# Observations" -- the canonical CIEDE2000 conformance set.
SHARMA_PAIRS = [
    ((50.0000, 2.6772, -79.7751), (50.0000, 0.0000, -82.7485), 2.0425),
    ((50.0000, 3.1571, -77.2803), (50.0000, 0.0000, -82.7485), 2.8615),
    ((50.0000, 2.8361, -74.0200), (50.0000, 0.0000, -82.7485), 3.4412),
    ((50.0000, -1.3802, -84.2814), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, -1.1848, -84.8006), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, -0.9009, -85.5211), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, 2.4900, -0.0010), (50.0000, -2.4900, 0.0009), 7.1792),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((63.0109, -31.0961, -5.8663), (62.8187, -29.7946, -4.0864), 1.2630),
    ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373),
    ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
]


@pytest.mark.parametrize("lab1,lab2,expected", SHARMA_PAIRS)
def test_delta_e_2000_matches_sharma_reference_data(lab1, lab2, expected):
    result = delta_e.delta_e_2000(np.array([lab1]), np.array([lab2]))

    assert float(result[0]) == pytest.approx(expected, abs=1e-4)


def test_delta_e_2000_is_zero_for_identical_colours():
    lab = np.array([[50.0, 10.0, -20.0]])

    assert float(delta_e.delta_e_2000(lab, lab)[0]) == pytest.approx(0.0, abs=1e-9)


def test_delta_e_2000_broadcasts_over_an_image():
    image_lab = np.zeros((3, 4, 3), dtype=np.float32)
    image_lab[..., 0] = 50.0
    reference = np.array([50.0, 0.0, 0.0], dtype=np.float32)

    result = delta_e.delta_e_2000(image_lab, reference)

    assert result.shape == (3, 4)
    assert np.allclose(result, 0.0, atol=1e-6)


def test_default_k_is_2_point_5():
    """ADR: k = 2.5 default, configurable."""
    assert delta_e.DEFAULT_K == 2.5


def test_deviant_mask_uses_scalar_threshold_k_times_sigma():
    """deviant = ΔE2000(pixel, pattern_mean_lab) >= k * sigma_delta_e."""
    reference = np.array([50.0, 0.0, 0.0], dtype=np.float32)
    lab = np.zeros((1, 3, 3), dtype=np.float32)
    lab[0, 0] = reference  # dE = 0
    lab[0, 1] = (52.0, 0.0, 0.0)
    lab[0, 2] = (70.0, 0.0, 0.0)

    distances = delta_e.delta_e_2000(lab, reference)
    sigma = 1.0
    mask = delta_e.deviant_mask(lab, reference, sigma_delta_e=sigma, k=2.5)

    assert mask.dtype == bool
    assert np.array_equal(mask, distances >= 2.5 * sigma)
    assert bool(mask[0, 0]) is False
    assert bool(mask[0, 2]) is True


def test_deviant_mask_boundary_is_inclusive():
    """The spec says `>=`, so a pixel exactly at the threshold IS deviant."""
    reference = np.array([50.0, 0.0, 0.0], dtype=np.float32)
    lab = np.array([[[51.0, 0.0, 0.0]]], dtype=np.float32)
    exact = float(delta_e.delta_e_2000(lab, reference)[0, 0])

    mask = delta_e.deviant_mask(lab, reference, sigma_delta_e=exact, k=1.0)

    assert bool(mask[0, 0]) is True
