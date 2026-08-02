"""Capture-guide geometry (Slice 4a, task 4a.2).

Spec: `vgroove-metrology` — the ROI comes from a "required capture-time bounding
box (operator-drawn or a fixed UI capture guide)". This project ships the FIXED
GUIDE variant (see `ui/capture_guide.py` for the rationale), so the box the UI
sends is a pure function of the image size and the chosen guide fractions — and
therefore unit-testable without Streamlit.
"""

from __future__ import annotations

import pytest

from ui.capture_guide import DEFAULT_HEIGHT_FRACTION, DEFAULT_WIDTH_FRACTION, guide_bbox

pytestmark = pytest.mark.unit


def test_the_guide_is_centred_in_the_frame():
    x, y, w, h = guide_bbox(1000, 800, width_fraction=0.5, height_fraction=0.5)

    assert (w, h) == (500, 400)
    assert x == 250
    assert y == 200


def test_the_guide_is_deterministic_for_the_same_frame():
    first = guide_bbox(640, 480)
    second = guide_bbox(640, 480)

    assert first == second


def test_the_guide_stays_inside_the_frame():
    x, y, w, h = guide_bbox(101, 77, width_fraction=0.99, height_fraction=0.99)

    assert x >= 0 and y >= 0
    assert x + w <= 101
    assert y + h <= 77


def test_the_guide_never_degenerates_to_zero_area():
    """`/vgroove` declares bbox_w/bbox_h with `gt=0`; a 0-width box is a 422."""
    x, y, w, h = guide_bbox(4, 4, width_fraction=0.01, height_fraction=0.01)

    assert w > 0 and h > 0


def test_default_fractions_are_a_sane_joint_window():
    assert 0.3 <= DEFAULT_WIDTH_FRACTION <= 0.9
    assert 0.3 <= DEFAULT_HEIGHT_FRACTION <= 0.9


@pytest.mark.parametrize("width,height", [(0, 100), (100, 0), (-5, 10)])
def test_a_non_positive_frame_is_rejected(width, height):
    with pytest.raises(ValueError):
        guide_bbox(width, height)


@pytest.mark.parametrize("fraction", [0.0, 1.5, -0.2])
def test_an_out_of_range_fraction_is_rejected(fraction):
    with pytest.raises(ValueError):
        guide_bbox(640, 480, width_fraction=fraction)
