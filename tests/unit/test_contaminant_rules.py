"""Morphology, area gates and AWS D1.1 rule attribution.

Spec: Requirements "Global Contaminated-Area Rule (AWS D1.1)",
"Critical Sub-Zone Rule Near Bevel", and the scenario
"Insufficient valid area after specular exclusion".
Design: `Module A Pipeline` steps 4, 8 and 9.
"""

from __future__ import annotations

import numpy as np
import pytest

from modules.contaminant import morphology, rules

pytestmark = pytest.mark.unit


# --- Morphology (design step 8) -------------------------------------------


def test_morphology_kernel_sizes_match_the_design():
    assert morphology.OPEN_KERNEL_SIZE == (3, 3)
    assert morphology.CLOSE_KERNEL_SIZE == (5, 5)


def test_open_then_close_removes_isolated_speckle():
    mask = np.zeros((40, 40), dtype=bool)
    mask[5, 5] = True
    mask[9, 20] = True

    cleaned = morphology.clean_mask(mask)

    assert cleaned.dtype == bool
    assert cleaned.sum() == 0


def test_open_then_close_preserves_a_solid_blob():
    mask = np.zeros((40, 40), dtype=bool)
    mask[10:25, 10:25] = True

    cleaned = morphology.clean_mask(mask)

    assert cleaned.sum() == pytest.approx(mask.sum(), rel=0.05)


def test_close_fills_small_holes_inside_a_blob():
    mask = np.zeros((40, 40), dtype=bool)
    mask[10:30, 10:30] = True
    mask[19:21, 19:21] = False

    cleaned = morphology.clean_mask(mask)

    assert bool(cleaned[19, 19]) is True


# --- Minimum-valid-area gate (design step 4) ------------------------------


def test_min_valid_area_ratio_default_is_50_percent():
    assert rules.MIN_VALID_AREA_RATIO == 0.50


def test_valid_area_below_half_the_roi_is_insufficient():
    assert rules.has_sufficient_valid_area(valid_area=4999, roi_area=10000) is False


def test_valid_area_at_exactly_half_the_roi_is_sufficient():
    assert rules.has_sufficient_valid_area(valid_area=5000, roi_area=10000) is True


def test_zero_roi_area_is_insufficient():
    assert rules.has_sufficient_valid_area(valid_area=0, roi_area=0) is False


# --- Area percentages -----------------------------------------------------


def test_area_pct_is_deviant_over_valid():
    assert rules.area_pct(deviant_area=25, valid_area=1000) == pytest.approx(2.5)


def test_area_pct_is_none_when_there_is_no_valid_area():
    assert rules.area_pct(deviant_area=0, valid_area=0) is None


# --- Rule attribution (design step 9) -------------------------------------


def test_thresholds_match_aws_d1_1_defaults():
    assert rules.GLOBAL_AREA_THRESHOLD_PCT == 2.0
    assert rules.CRITICAL_AREA_THRESHOLD_PCT == 0.5


def test_no_rule_fires_below_both_thresholds():
    assert rules.evaluate(global_area_pct=1.9, critical_area_pct=0.4) == []


def test_global_rule_fires_at_or_above_2_percent():
    fired = rules.evaluate(global_area_pct=2.0, critical_area_pct=0.0)

    assert fired == ["global area rule (AWS D1.1, threshold=2.0%)"]


def test_critical_rule_fires_even_when_the_global_rule_does_not():
    """Scenario: Critical sub-zone exceeds threshold."""
    fired = rules.evaluate(global_area_pct=0.1, critical_area_pct=0.5)

    assert fired == ["critical sub-zone rule (threshold=0.5%)"]


def test_both_rules_fire_and_both_are_reported():
    """Scenario: Both rules fire — report both, not only the first."""
    fired = rules.evaluate(global_area_pct=3.0, critical_area_pct=1.0)

    assert fired == [
        "global area rule (AWS D1.1, threshold=2.0%)",
        "critical sub-zone rule (threshold=0.5%)",
    ]


def test_undefined_critical_sub_zone_cannot_fire_the_critical_rule():
    fired = rules.evaluate(global_area_pct=3.0, critical_area_pct=None)

    assert fired == ["global area rule (AWS D1.1, threshold=2.0%)"]


def test_thresholds_are_configurable_and_reflected_in_the_attribution():
    fired = rules.evaluate(
        global_area_pct=1.0,
        critical_area_pct=None,
        global_threshold_pct=0.75,
    )

    assert fired == ["global area rule (AWS D1.1, threshold=0.75%)"]
