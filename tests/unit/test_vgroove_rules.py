"""Task 1b.10 (part 1) — acceptance rules and the result contract.

Spec: Requirements "Acceptance Range — Included Angle (AWS D1.1)",
"Acceptance Range — Root Gap (AWS D1.1)" and "RECHAZADO vs NO MEDIBLE
Distinction".
"""

from __future__ import annotations

import pytest

from modules.vgroove import result as result_module, rules
from modules.vgroove.result import VGrooveResult, Verdict, no_medible

pytestmark = pytest.mark.unit

ANGLE_RULE = "included angle out of AWS D1.1 range (55-65°)"
GAP_RULE = "root gap out of AWS D1.1 range (2.0-3.0mm)"


def test_default_acceptance_ranges_match_aws_d1_1():
    assert (rules.ANGLE_MIN_DEG, rules.ANGLE_MAX_DEG) == (55.0, 65.0)
    assert (rules.GAP_MIN_MM, rules.GAP_MAX_MM) == (2.0, 3.0)


@pytest.mark.parametrize("angle", [55.0, 60.0, 65.0])
def test_angle_inside_the_range_fires_nothing(angle):
    assert rules.evaluate(angle, 2.5) == []


@pytest.mark.parametrize("angle", [54.9, 65.1, 70.0])
def test_angle_outside_the_range_fires_the_named_rule(angle):
    assert rules.evaluate(angle, 2.5) == [ANGLE_RULE]


@pytest.mark.parametrize("gap", [2.0, 2.5, 3.0])
def test_gap_inside_the_range_fires_nothing(gap):
    assert rules.evaluate(60.0, gap) == []


@pytest.mark.parametrize("gap", [1.9, 3.1, 4.0])
def test_gap_outside_the_range_fires_the_named_rule(gap):
    assert rules.evaluate(60.0, gap) == [GAP_RULE]


def test_both_rules_can_fire_for_one_measurement():
    assert rules.evaluate(70.0, 4.0) == [ANGLE_RULE, GAP_RULE]


def test_rule_names_track_configured_thresholds():
    assert "50-70" in rules.angle_rule_name(50.0, 70.0)
    assert "1.5-3.5" in rules.gap_rule_name(1.5, 3.5)


# --- result contract ------------------------------------------------------


def test_no_medible_carries_a_cause_and_no_measurement():
    outcome = no_medible(result_module.CAUSE_IMAGE_BLURRY)

    assert outcome.verdict == Verdict.NO_MEDIBLE
    assert outcome.cause == "image blurry"
    assert outcome.fired_rules == []
    assert outcome.angle_deg is None
    assert outcome.root_gap_mm is None


def test_no_medible_rejects_an_unknown_cause():
    with pytest.raises(ValueError, match="unknown NO MEDIBLE cause"):
        no_medible("something went wrong")


def test_the_five_no_medible_causes_are_the_decision_tree_branches():
    assert result_module.NO_MEDIBLE_CAUSES == (
        "image blurry",
        "reference object not found",
        "insufficient resolution",
        "bevel vertex not visible",
        "root-face edges not found",
    )


def test_result_field_order_matches_the_interfaces_contract():
    """Slice 2/3a serialise these positionally; ``fired_rules`` sits where
    ``ContaminantResult`` puts it so both modules share one shape."""
    fields = [field.name for field in VGrooveResult.__dataclass_fields__.values()]

    assert fields == [
        "verdict",
        "cause",
        "fired_rules",
        "angle_deg",
        "root_gap_mm",
        "K_px_mm",
    ]


def test_verdict_vocabulary_is_shared_with_module_a():
    from modules.contaminant import Verdict as ContaminantVerdict

    assert Verdict.APROBADO == ContaminantVerdict.APROBADO
    assert Verdict.RECHAZADO == ContaminantVerdict.RECHAZADO
    assert Verdict.NO_MEDIBLE == ContaminantVerdict.NO_MEDIBLE
