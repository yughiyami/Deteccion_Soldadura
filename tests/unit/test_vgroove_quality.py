"""Task 1b.2 — blur gate via variance of the Laplacian.

Spec: Requirement "Blurry Image Detection".
Design: `Module B Pipeline` step 1 (the gate runs FIRST, before any geometry).
"""

from __future__ import annotations

import pytest

from modules.vgroove import quality
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.unit


def test_variance_of_laplacian_is_higher_for_a_sharp_capture():
    sharp = quality.variance_of_laplacian(fx.in_range_capture())
    blurry = quality.variance_of_laplacian(fx.blurry_capture())

    assert sharp > blurry * 10


def test_sharp_capture_passes_the_blur_gate():
    assert quality.is_sharp(fx.in_range_capture()) is True


def test_blurred_capture_fails_the_blur_gate():
    assert quality.is_sharp(fx.blurry_capture()) is False


def test_blur_threshold_is_configurable():
    capture = fx.in_range_capture()
    measured = quality.variance_of_laplacian(capture)

    assert quality.is_sharp(capture, threshold=measured + 1.0) is False
    assert quality.is_sharp(capture, threshold=measured - 1.0) is True


def test_gate_accepts_single_channel_input():
    import cv2

    gray = cv2.cvtColor(fx.in_range_capture(), cv2.COLOR_BGR2GRAY)

    assert quality.is_sharp(gray) is True
