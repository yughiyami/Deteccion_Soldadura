"""Final verdict gate: no default, and APROBADO against the evidence needs a reason."""

from __future__ import annotations

import pytest

from ui import dictamen

pytestmark = pytest.mark.unit

OK = {"verdict": "APROBADO", "provenance": "automatic"}
REJECTED = {"verdict": "RECHAZADO", "fired_rules": ["x"]}
UNMEASURABLE = {"verdict": "NO MEDIBLE", "cause": "Vértice no visible"}
MANUAL_OK = {"verdict": "APROBADO", "provenance": "manual"}
REASON = "Se revisó la junta a simple vista y cumple; el módulo falló por un reflejo."


def decide(verdict, observations="", **measurements):
    return dictamen.decide(verdict, observations, measurements)


# --- there is no default -----------------------------------------------------------


@pytest.mark.parametrize("choice", [None, "", "aprobado", "Aprobado", "OK", "NO MEDIBLE", 1])
def test_without_an_explicit_valid_choice_confirmation_is_impossible(choice):
    decision = decide(choice, REASON, vgroove=OK)

    assert decision.can_confirm is False
    assert "dictamen" in decision.message.lower()
    assert decision.conflicts == ()


def test_the_options_do_not_include_a_default_and_offer_exactly_the_two_verdicts():
    assert dictamen.OPTIONS == ("APROBADO", "RECHAZADO")


# --- RECHAZADO is never contradicted by the evidence ------------------------------------


@pytest.mark.parametrize(
    "measurements",
    [{}, {"vgroove": OK}, {"vgroove": REJECTED}, {"contaminant": UNMEASURABLE}],
)
def test_rejecting_needs_no_justification(measurements):
    decision = dictamen.decide("RECHAZADO", "", measurements)

    assert decision.can_confirm is True
    assert decision.needs_justification is False
    assert decision.conflicts == ()


# --- APROBADO against the evidence ----------------------------------------------------------


@pytest.mark.parametrize("measurements", [{}, {"vgroove": OK}, {"vgroove": OK, "contaminant": OK}, {"vgroove": MANUAL_OK}])
def test_approving_consistent_evidence_needs_no_justification(measurements):
    decision = dictamen.decide("APROBADO", "", measurements)

    assert decision.can_confirm is True
    assert decision.needs_justification is False
    assert decision.message is None


@pytest.mark.parametrize("module", ["vgroove", "contaminant"])
@pytest.mark.parametrize("evidence", [REJECTED, UNMEASURABLE])
def test_approving_against_a_rejected_or_unmeasurable_module_requires_a_justification(module, evidence):
    decision = decide("APROBADO", "", **{module: evidence})

    assert decision.needs_justification is True
    assert decision.can_confirm is False
    assert len(decision.conflicts) == 1
    assert evidence["verdict"] in decision.conflicts[0]
    assert "observaciones" in decision.message.lower()


@pytest.mark.parametrize("observations", ["", "   ", "\n\t", "ok", "a" * (dictamen.MIN_JUSTIFICATION_CHARS - 1)])
def test_a_blank_or_token_justification_does_not_count(observations):
    assert decide("APROBADO", observations, vgroove=REJECTED).can_confirm is False


def test_a_written_justification_unlocks_the_confirmation():
    decision = decide("APROBADO", REASON, vgroove=REJECTED)

    assert decision.can_confirm is True
    assert decision.needs_justification is True  # the notice stays visible
    assert decision.message is None


def test_the_justification_is_measured_after_stripping_whitespace():
    padded = " " * 40 + "ok" + " " * 40

    assert decide("APROBADO", padded, vgroove=REJECTED).can_confirm is False
    assert decide("APROBADO", None, vgroove=REJECTED).can_confirm is False


def test_every_conflicting_module_is_listed_in_order():
    decision = decide("APROBADO", "", contaminant=UNMEASURABLE, vgroove=REJECTED)

    assert [("Módulo A" in c, "Módulo B" in c) for c in decision.conflicts] == [(True, False), (False, True)]


def test_a_no_medible_module_with_a_manual_value_is_not_a_conflict():
    manual_no_medible = {"verdict": "NO MEDIBLE", "provenance": "manual"}

    assert dictamen.conflicts({"vgroove": manual_no_medible, "contaminant": MANUAL_OK}) == ()


@pytest.mark.parametrize("junk", [None, "RECHAZADO", 3, [], {}])
def test_malformed_measurements_are_ignored_not_raised(junk):
    assert dictamen.conflicts({"vgroove": junk}) == ()
    assert dictamen.conflicts(None) == ()
