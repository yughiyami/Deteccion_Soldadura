"""Display translation of module rule names (the module strings never change)."""

from __future__ import annotations

import pytest

from modules.contaminant import rules as contaminant_rules
from modules.vgroove import rules as vgroove_rules
from ui import rule_names

pytestmark = pytest.mark.unit


def test_the_contaminant_rules_keep_their_threshold_numbers():
    assert rule_names.display(contaminant_rules.global_rule_name()) == (
        "Regla de área global (AWS D1.1, umbral 2.0 %)"
    )
    assert rule_names.display(contaminant_rules.critical_rule_name()) == (
        "Regla de la subzona crítica (umbral 0.5 %)"
    )


def test_the_documented_literals_translate():
    assert rule_names.display("global area rule (AWS D1.1, threshold=2.0%)").startswith("Regla de área global")
    assert rule_names.display("critical sub-zone rule (threshold=0.5%)").startswith("Regla de la subzona crítica")


def test_the_vgroove_rules_keep_their_ranges():
    assert rule_names.display(vgroove_rules.angle_rule_name()) == (
        "Ángulo incluido fuera del rango AWS D1.1 (55-65°)"
    )
    assert rule_names.display(vgroove_rules.gap_rule_name()) == (
        "Separación de raíz fuera del rango AWS D1.1 (2.0-3.0 mm)"
    )


@pytest.mark.parametrize("threshold", [0.25, 1.0, 2.0, 7.5, 12.3456])
def test_retuned_thresholds_still_translate_with_their_number(threshold):
    name = contaminant_rules.global_rule_name(threshold)
    shown = rule_names.display(name)

    assert shown.startswith("Regla de área global")
    assert contaminant_rules._format_threshold(threshold) in shown


@pytest.mark.parametrize("low,high", [(50.0, 70.0), (58.5, 61.5)])
def test_retuned_vgroove_ranges_keep_their_numbers(low, high):
    shown = rule_names.display(vgroove_rules.angle_rule_name(low, high))

    assert shown.startswith("Ángulo incluido fuera del rango AWS D1.1")
    assert vgroove_rules._trim(low) in shown and vgroove_rules._trim(high) in shown


@pytest.mark.parametrize(
    "unknown",
    ["weld porosity rule (ISO 5817, limit=3%)", "", "   ", "regla ya en español", "global area rule", "global area rule (threshold=abc%)"],
)
def test_unknown_rules_come_back_verbatim(unknown):
    assert rule_names.display(unknown) == unknown


@pytest.mark.parametrize("junk", [None, 3, 2.5, ["x"]])
def test_non_string_rules_do_not_raise(junk):
    assert rule_names.display(junk) == ("" if junk is None else str(junk))


def test_display_all_translates_each_and_tolerates_none():
    shown = rule_names.display_all([contaminant_rules.global_rule_name(), "otra regla"])

    assert shown[0].startswith("Regla de área global") and shown[1] == "otra regla"
    assert rule_names.display_all(None) == []
