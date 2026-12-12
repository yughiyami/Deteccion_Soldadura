"""Pre-weld advisor review fixes: confidence caps, E7018 voltage, tie-break, interpass."""

from __future__ import annotations

import pytest

from modules.preweld_advisor import Confidence, recommend
from tests.unit.preweld_helpers import codes, iter_measures, option, span

pytestmark = pytest.mark.unit

# --- 5. A Measure never outranks how its row was chosen -----------------------


@pytest.mark.parametrize("thickness", [2.0, 3.2, 4.0, 6.4, 6.41, 10.0, 20.0])
def test_er70s6_electrical_values_are_capped_at_the_thickness_rule(thickness):
    params = option(recommend("astm_a36", "dinamica", thickness), "ER70S-6").parameters

    assert params.diameter_mm.confidence is Confidence.PRACTICA_GENERAL
    for measure in (params.amperage_a, params.voltage_v):
        assert measure.confidence is Confidence.PRACTICA_GENERAL
        assert "lincoln_superarc_l56" in measure.source_ids
        assert "practica_general" in measure.source_ids
        assert "práctica general" in measure.note.lower()
    assert any("práctica general" in note.lower() and "espesor" in note.lower() for note in params.notes)


def test_spray_above_6_4_mm_is_capped_too():
    params = option(recommend("astm_a36", "dinamica", 10.0), "ER70S-6").parameters

    assert params.transfer == "spray"
    assert params.amperage_a.confidence is Confidence.PRACTICA_GENERAL


def test_smaw_diameter_fallback_caps_amperage_and_voltage_and_says_why():
    params = option(recommend("astm_a36", "estatica", 10.0), "E6010").parameters

    assert params.diameter_mm.minimum == 3.2  # 4.0 mm has no data
    assert params.diameter_mm.confidence is Confidence.PRACTICA_GENERAL
    for measure in (params.amperage_a, params.voltage_v):
        assert measure.confidence is Confidence.PRACTICA_GENERAL
        assert "practica_general" in measure.source_ids
        assert "4.0" in measure.note and "3.2" in measure.note
    assert any("4.0" in note and "3.2" in note for note in params.notes)


def test_smaw_without_fallback_keeps_the_row_confidence():
    params = option(recommend("astm_a572_50", "dinamica", 5.0), "E7018").parameters

    assert params.amperage_a.confidence is Confidence.VERIFICADO


@pytest.mark.parametrize(
    "material,load,thickness",
    [("astm_a36", "dinamica", t) for t in (2.0, 5.0, 10.0, 30.0)]
    + [("astm_a36", "estatica", t) for t in (2.0, 5.0, 10.0)]
    + [("al_6061_t6", "estatica", 6.4), ("ss_304l", "estatica", 8.0)],
)
def test_no_electrical_value_outranks_a_trade_practice_diameter(material, load, thickness):
    rec = recommend(material, load, thickness)
    for opt in [rec.primary, *rec.alternatives]:
        params = opt.parameters
        if params.diameter_mm.confidence is not Confidence.PRACTICA_GENERAL:
            continue
        for measure in (params.amperage_a, params.voltage_v):
            if measure.minimum is not None:
                assert measure.confidence is Confidence.PRACTICA_GENERAL, opt.designation


# --- 6. Unsourced ER70S-6 claims are labelled as trade practice ----------------


def test_unsourced_er70s6_position_and_fusion_claims_say_they_are_trade_practice():
    notes = option(recommend("astm_a36", "dinamica", 10.0), "ER70S-6").parameters.notes
    claim = next(n for n in notes if "plana" in n)

    assert "horizontal" in claim and "falta de fusión" in claim
    assert "práctica general" in claim.lower()


# --- 7. E7018 voltage: one source per number ------------------------------------


@pytest.mark.parametrize("designation", ["E7018", "E7018-1"])
@pytest.mark.parametrize("thickness,diameter,nominal", [(2.0, 2.4, "22.6"), (5.0, 3.2, "22.6"), (10.0, 4.0, "23.2")])
def test_e7018_voltage_is_the_ufgs_span_and_esab_nominal_is_a_noted_second_source(
    designation, thickness, diameter, nominal
):
    if designation == "E7018":
        rec = recommend("astm_a572_50", "dinamica", thickness)
    else:
        rec = recommend("astm_a36", "estatica", thickness, low_temperature_service=True)
    params = option(rec, designation).parameters

    assert params.diameter_mm.minimum == diameter
    assert span(params.voltage_v) == (25.0, 28.0)
    assert params.voltage_v.confidence is Confidence.VERIFICADO
    assert params.voltage_v.source_ids == ("ufgs_05090a",)
    esab = next(n for n in params.notes if "ESAB" in n and nominal in n)
    assert "7018-1 Prime" in esab and "UFGS" in esab
    assert ("±2 V" in " ".join(params.notes)) is (diameter != 3.2)


# --- 8. AISI 4140 preheat: the sources disagree ----------------------------------


def test_aisi_4140_preheat_is_secondary_because_the_sources_disagree():
    rec = recommend("aisi_4140", "estructural", 25.0)

    assert rec.primary.preheat.minimum_c.confidence is Confidence.SECUNDARIO
    discrepancy = next(w for w in rec.warnings if w.code == "PRECALENTAMIENTO_DISCREPANTE")
    assert discrepancy.confidence is Confidence.SECUNDARIO


def test_aisi_1045_preheat_stays_verified():
    pre = recommend("aisi_1045", "estatica", 20.0).primary.preheat
    assert pre.minimum_c.confidence is Confidence.VERIFICADO


# --- 9. Base metal above a known interpass maximum -------------------------------


@pytest.mark.parametrize(
    "material,limit",
    [("al_6061_t6", 120.0), ("al_5083", 120.0), ("ss_304l", 150.0), ("ss_316l", 150.0), ("astm_a514", 200.0)],
)
def test_base_metal_above_the_interpass_maximum_is_a_critical_warning(material, limit):
    rec = recommend(material, "estatica", 10.0, base_metal_temp_c=limit + 5.0)

    warning = next(w for w in rec.warnings if w.code == "TEMPERATURA_ENTRE_PASADAS_EXCEDIDA")
    assert warning.severity == "critico"
    assert f"{limit:g}" in warning.text and f"{limit + 5.0:g}" in warning.text


@pytest.mark.parametrize(
    "material,limit",
    [("al_6061_t6", 120.0), ("ss_304l", 150.0), ("astm_a514", 200.0)],
)
def test_base_metal_at_or_below_the_interpass_maximum_does_not_warn(material, limit):
    for temperature in (limit, limit - 1.0, None, 20.0):
        rec = recommend(material, "estatica", 10.0, base_metal_temp_c=temperature)
        assert "TEMPERATURA_ENTRE_PASADAS_EXCEDIDA" not in codes(rec.warnings)


def test_materials_without_a_known_interpass_maximum_never_get_that_warning():
    for material in ("astm_a36", "aisi_1045", "aisi_4140", "fundicion_gris"):
        rec = recommend(material, "estatica", 10.0, base_metal_temp_c=300.0)
        assert "TEMPERATURA_ENTRE_PASADAS_EXCEDIDA" not in codes(rec.warnings)


# --- 10. Aluminium ties go to the thinner (cooler) row ----------------------------


@pytest.mark.parametrize(
    "thickness,tabulated,wire,amps,volts",
    [(2.0, 1.6, 0.9, 90.0, 23.0), (4.8, 3.2, 0.9, 130.0, 24.0), (7.95, 6.4, 0.9, 170.0, 25.0)],
)
def test_aluminium_equidistant_thickness_picks_the_thinner_row(thickness, tabulated, wire, amps, volts):
    params = recommend("al_6061_t6", "estatica", thickness).primary.parameters

    assert params.tabulated_thickness_mm == tabulated
    assert params.diameter_mm.minimum == wire
    assert params.amperage_a.minimum == amps and params.voltage_v.minimum == volts
    note = next(n for n in params.notes if "empate" in n.lower())
    assert "más delgada" in note and "más gruesa" not in note


def test_every_measure_with_a_value_still_has_confidence_and_sources():
    rec = recommend("astm_a36", "dinamica", 10.0)
    for opt in [rec.primary, *rec.alternatives]:
        for measure in iter_measures(opt):
            if measure.minimum is not None or measure.maximum is not None:
                assert measure.confidence is not None and measure.source_ids


def test_weakest_confidence_is_the_least_reliable_link():
    from modules.preweld_advisor.sources import weakest

    assert weakest(Confidence.VERIFICADO, Confidence.SECUNDARIO) is Confidence.SECUNDARIO
    assert weakest(Confidence.SECUNDARIO, Confidence.PRACTICA_GENERAL) is Confidence.PRACTICA_GENERAL
    assert weakest(Confidence.VERIFICADO) is Confidence.VERIFICADO
