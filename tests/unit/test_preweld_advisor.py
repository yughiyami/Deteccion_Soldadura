"""Pre-weld advisor rules: consumables, preheat, parameters and advice.

Golden numbers are copied from `docs/investigacion_fase2.md` section 2, the only
source of truth for the module.
"""

from __future__ import annotations

import pytest

from modules.preweld_advisor import Confidence, recommend
from tests.unit.preweld_helpers import (
    codes,
    designations,
    option,
    options,
    span,
)

pytestmark = pytest.mark.unit

NO_DATA = "sin dato verificado; usar la ficha del fabricante"
CARBON = ["astm_a36", "astm_a572_50", "astm_a53_b", "astm_a106_b"]


# --- Carbon steel: consumable selection ----------------------------------------


@pytest.mark.parametrize("material", ["astm_a36", "astm_a53_b"])
@pytest.mark.parametrize("thickness", [3.0, 4.0, 6.0])
def test_static_thin_a36_or_a53_gets_e6013_with_e7018_as_alternative(material, thickness):
    rec = recommend(material, "estatica", thickness)

    assert rec.primary.designation == "E6013"
    assert rec.primary.preheat.category == "A"
    assert option(rec, "E7018").preheat.category == "B"
    assert option(rec, "ER70S-6").preheat.category == "B"
    assert option(rec, "E6010").preheat.category == "A"


@pytest.mark.parametrize("material", ["astm_a36", "astm_a53_b"])
def test_six_millimetre_boundary_is_inclusive(material):
    assert recommend(material, "estatica", 6.0).primary.designation == "E6013"
    assert recommend(material, "estatica", 6.01).primary.designation == "E7018"


@pytest.mark.parametrize("load", ["dinamica", "estructural"])
def test_dynamic_and_structural_loads_never_get_e6013(load):
    rec = recommend("astm_a36", load, 4.0)

    assert rec.primary.designation == "E7018"
    assert "E6013" not in designations(rec)
    assert "E6010" not in designations(rec)


def test_thick_static_plate_gets_e7018_primary_and_e6010_alternative_for_a36():
    rec = recommend("astm_a36", "estatica", 25.0)

    assert rec.primary.designation == "E7018"
    assert rec.primary.preheat.category == "B"
    assert "E6010" in designations(rec)
    assert "E6013" not in designations(rec)


@pytest.mark.parametrize("material", ["astm_a572_50", "astm_a106_b"])
@pytest.mark.parametrize("load", ["estatica", "dinamica", "estructural"])
@pytest.mark.parametrize("thickness", [2.0, 4.0, 6.0, 10.0, 40.0, 80.0])
def test_a572_and_a106_never_get_e6010_or_e6013(material, load, thickness):
    rec = recommend(material, load, thickness)

    assert rec.primary.designation == "E7018"
    assert not {"E6010", "E6013"} & set(designations(rec))
    assert all(o.preheat.category == "B" for o in options(rec))


@pytest.mark.parametrize("material", CARBON)
@pytest.mark.parametrize("load", ["estatica", "dinamica", "estructural"])
def test_er70s6_gmaw_is_always_an_alternative_in_category_b(material, load):
    rec = recommend(material, load, 10.0)

    gmaw = option(rec, "ER70S-6")
    assert gmaw.process == "GMAW"
    assert gmaw.preheat.category == "B"
    assert gmaw in rec.alternatives


def test_e6010_is_offered_for_static_a36_or_a53_only():
    assert "E6010" in designations(recommend("astm_a53_b", "estatica", 4.0))
    assert "E6010" not in designations(recommend("astm_a36", "dinamica", 4.0))
    assert "E6010" not in designations(recommend("astm_a572_50", "estatica", 4.0))


@pytest.mark.parametrize("material", CARBON)
def test_low_temperature_service_selects_e7018_1(material):
    rec = recommend(material, "estatica", 4.0, low_temperature_service=True)

    assert rec.primary.designation == "E7018-1"
    assert rec.primary.confidence is Confidence.VERIFICADO
    assert not {"E6010", "E6013"} & set(designations(rec))
    assert rec.primary.preheat.category == "B"


def test_low_temperature_service_on_a_non_carbon_material_warns_without_inventing_data():
    rec = recommend("aisi_4140", "estatica", 10.0, low_temperature_service=True)

    assert "SERVICIO_BAJA_TEMPERATURA_SIN_DATO" in codes(rec.warnings)
    assert "E7018-1" not in designations(rec)


# --- Carbon steel: preheat (AWS D1.1 table as reproduced by UFC 3-320-01A) ------

CAT_B = [(3.0, None), (19.0, None), (19.01, 10.0), (38.0, 10.0), (38.01, 66.0), (63.5, 66.0), (63.51, 107.0), (100.0, 107.0)]
CAT_A = [(3.0, None), (19.0, None), (19.01, 66.0), (38.0, 66.0), (38.01, 107.0), (63.5, 107.0), (63.51, 150.0), (100.0, 150.0)]


@pytest.mark.parametrize("thickness,expected", CAT_B)
def test_category_b_preheat_at_the_exact_table_boundaries(thickness, expected):
    pre = recommend("astm_a572_50", "dinamica", thickness).primary.preheat

    assert pre.category == "B"
    assert pre.minimum_c.minimum == expected
    assert pre.minimum_c.unit == "°C"
    assert pre.minimum_c.confidence is Confidence.VERIFICADO
    assert "ufc_3_320_01a" in pre.minimum_c.source_ids


@pytest.mark.parametrize("thickness,expected", CAT_A)
def test_category_a_preheat_at_the_exact_table_boundaries(thickness, expected):
    rec = recommend("astm_a36", "estatica", thickness)
    pre = option(rec, "E6010").preheat

    assert pre.category == "A"
    assert pre.minimum_c.minimum == expected


def test_preheat_is_computed_per_option_not_shared():
    rec = recommend("astm_a36", "estatica", 6.0)
    # at 6 mm both are 0, so use the E6010 vs E7018 pair on a thicker plate
    thick = recommend("astm_a36", "estatica", 30.0)

    assert option(thick, "E6010").preheat.minimum_c.minimum == 66.0
    assert option(thick, "E7018").preheat.minimum_c.minimum == 10.0
    assert option(thick, "ER70S-6").preheat.minimum_c.minimum == 10.0
    assert rec.primary.preheat.minimum_c.minimum is None


def test_a_zero_table_value_is_reported_as_not_required():
    pre = recommend("astm_a572_50", "estatica", 10.0).primary.preheat

    assert pre.status == "no_requerido"
    assert pre.minimum_c.minimum is None
    assert pre.minimum_c.maximum is None
    assert "No requiere precalentamiento" in pre.minimum_c.reason
    assert "AWS D1.1" in pre.minimum_c.reason


def test_not_required_keeps_the_table_confidence_and_sources_on_the_null_measure():
    verified = recommend("astm_a36", "dinamica", 10.0).primary.preheat.minimum_c
    by_analogy = recommend("astm_a106_b", "dinamica", 10.0).primary.preheat.minimum_c

    assert verified.minimum is None and verified.reason
    assert verified.confidence is Confidence.VERIFICADO
    assert "ufc_3_320_01a" in verified.source_ids
    assert by_analogy.minimum is None
    assert by_analogy.confidence is Confidence.SECUNDARIO
    assert "ufc_3_320_01a" in by_analogy.source_ids


@pytest.mark.parametrize("material", CARBON)
@pytest.mark.parametrize("thickness", [3.0, 10.0, 19.0])
def test_no_carbon_steel_option_ever_reports_zero_celsius_as_a_minimum(material, thickness):
    rec = recommend(material, "estatica", thickness)

    for opt in options(rec):
        assert opt.preheat.minimum_c.minimum != 0.0
        if opt.preheat.status == "no_requerido":
            assert opt.preheat.minimum_c.minimum is None


@pytest.mark.parametrize("temp", [-0.1, -5.0, -40.0])
def test_a36_10mm_below_zero_still_requires_heating_to_21_c_by_the_cold_metal_rule(temp):
    pre = recommend("astm_a36", "dinamica", 10.0, base_metal_temp_c=temp).primary.preheat

    assert pre.status == "requerido"
    assert pre.minimum_c.minimum == 21.0
    assert pre.minimum_c.confidence is Confidence.VERIFICADO
    assert "21" in (pre.minimum_c.note or "")


def test_a_nonzero_table_value_is_reported_as_required():
    pre = recommend("astm_a572_50", "estatica", 30.0).primary.preheat

    assert pre.status == "requerido"
    assert pre.minimum_c.minimum == 10.0


@pytest.mark.parametrize(
    "thickness,table_value,expected",
    [(10.0, 0.0, 21.0), (19.0, 0.0, 21.0), (30.0, 10.0, 21.0), (50.0, 66.0, 66.0), (80.0, 107.0, 107.0)],
)
def test_sub_zero_base_metal_raises_the_minimum_to_21_or_the_table_value(
    thickness, table_value, expected
):
    pre = recommend(
        "astm_a572_50", "estatica", thickness, base_metal_temp_c=-5.0
    ).primary.preheat

    assert pre.minimum_c.minimum == expected
    assert pre.status == "requerido"
    assert "21" in (pre.minimum_c.note or "")


def test_base_metal_at_exactly_zero_is_not_sub_zero():
    pre = recommend("astm_a572_50", "estatica", 10.0, base_metal_temp_c=0.0).primary.preheat
    assert pre.status == "no_requerido"
    assert pre.minimum_c.minimum is None


def test_sub_zero_applies_to_category_a_as_well():
    rec = recommend("astm_a36", "estatica", 4.0, base_metal_temp_c=-10.0)
    assert rec.primary.designation == "E6013"
    assert rec.primary.preheat.minimum_c.minimum == 21.0


def test_unknown_base_metal_temperature_adds_the_footnote_as_advice():
    unknown = recommend("astm_a36", "estatica", 10.0)
    known = recommend("astm_a36", "estatica", 10.0, base_metal_temp_c=15.0)

    assert "PRECALENTAMIENTO_METAL_BASE_FRIO" in codes(unknown.process_advice)
    assert "PRECALENTAMIENTO_METAL_BASE_FRIO" not in codes(known.process_advice)
    # and it does not silently change the number
    assert unknown.primary.preheat.minimum_c.minimum is None


def test_thickness_below_three_millimetres_is_outside_the_table():
    rec = recommend("astm_a36", "dinamica", 2.0)
    pre = rec.primary.preheat

    assert pre.minimum_c.minimum is None
    assert "3 mm" in pre.minimum_c.reason
    assert any("3 mm" in note for note in pre.notes)


def test_below_three_millimetres_and_sub_zero_does_not_invent_a_minimum():
    rec = recommend("astm_a36", "dinamica", 2.0, base_metal_temp_c=-5.0)

    assert rec.primary.preheat.minimum_c.minimum is None
    assert "METAL_BASE_FRIO_SIN_DATO" in codes(rec.warnings)


def test_exactly_three_millimetres_uses_the_first_row():
    assert recommend("astm_a36", "dinamica", 3.0).primary.preheat.status == "no_requerido"


def test_a106_uses_the_a53_row_by_analogy_with_secondary_confidence():
    pre = recommend("astm_a106_b", "estatica", 30.0).primary.preheat
    a53 = recommend("astm_a53_b", "dinamica", 30.0).primary.preheat

    assert pre.minimum_c.minimum == a53.minimum_c.minimum == 10.0
    assert pre.minimum_c.confidence is Confidence.SECUNDARIO
    assert any("A53" in note for note in pre.notes)
    assert a53.minimum_c.confidence is Confidence.VERIFICADO


def test_d1_1_edition_caveat_is_present_only_when_the_table_is_used():
    for material in CARBON:
        assert "1996" in recommend(material, "estatica", 10.0).edition_caveat
    for material in ("aisi_1045", "ss_304l", "al_6061_t6", "fundicion_gris", "astm_a514"):
        assert recommend(material, "estatica", 10.0).edition_caveat is None


# --- Other materials -----------------------------------------------------------


@pytest.mark.parametrize(
    "thickness,expected",
    [(5.0, 10.0), (19.0, 10.0), (19.01, 52.0), (38.0, 52.0), (38.01, 79.0), (63.5, 79.0)],
)
def test_a514_preheat_steps(thickness, expected):
    rec = recommend("astm_a514", "estatica", thickness)
    pre = rec.primary.preheat

    assert pre.minimum_c.minimum == expected
    assert pre.minimum_c.confidence is Confidence.SECUNDARIO
    assert span(pre.interpass_max_c) == (None, 200.0)
    assert rec.requires_qualified_wps is True
    assert "A514_NO_PRECALIFICADO" in codes(rec.warnings)


def test_a514_above_63_5_has_no_preheat_value_and_says_why():
    rec = recommend("astm_a514", "estatica", 63.51)
    pre = rec.primary.preheat

    assert pre.minimum_c.minimum is None
    assert NO_DATA in pre.minimum_c.reason
    assert pre.status == "sin_dato"


def test_a514_filler_changes_at_63_5():
    assert recommend("astm_a514", "estatica", 63.5).primary.designation == "E11018M"
    assert recommend("astm_a514", "estatica", 63.51).primary.designation == "E10018M"


def test_a514_electrical_parameters_have_no_verified_data():
    params = recommend("astm_a514", "dinamica", 20.0).primary.parameters

    assert params.amperage_a.minimum is None
    assert NO_DATA in params.amperage_a.reason
    assert NO_DATA in params.voltage_v.reason


def test_aisi_1045():
    static = recommend("aisi_1045", "estatica", 20.0)
    dynamic = recommend("aisi_1045", "dinamica", 20.0)

    assert static.primary.designation == "E7018"
    assert designations(static)[1:] == ["E100XX"]
    assert dynamic.primary.designation == "E100XX"
    assert designations(dynamic)[1:] == ["E7018"]
    assert static.requires_qualified_wps is True
    pre = static.primary.preheat
    assert pre.minimum_c.minimum == 200.0
    assert pre.minimum_c.confidence is Confidence.VERIFICADO
    assert pre.interpass_max_c.maximum is None and pre.interpass_max_c.reason


def test_aisi_4140_exposes_the_conservative_value_and_the_discrepancy():
    rec = recommend("aisi_4140", "estructural", 25.0)

    pre = rec.primary.preheat
    assert pre.minimum_c.minimum == 350.0
    assert rec.requires_qualified_wps is True
    assert rec.primary.designation == "E10018-D2"
    assert designations(rec)[1:] == ["E7018"]
    warning = next(w for w in rec.warnings if w.code == "PRECALENTAMIENTO_DISCREPANTE")
    assert "350" in warning.text and "204" in warning.text and "316" in warning.text
    assert warning.severity in {"precaucion", "critico"}
    assert {"kobelco_medium_carbon", "fabricator_heat_treatable"} <= set(warning.source_ids)


def test_aisi_4140_static_uses_e7018_with_e10018_d2_alternative():
    rec = recommend("aisi_4140", "estatica", 25.0)
    assert rec.primary.designation == "E7018"
    assert designations(rec)[1:] == ["E10018-D2"]
    assert option(rec, "E10018-D2").parameters.amperage_a.minimum is None


@pytest.mark.parametrize("material", ["ss_304l", "ss_316l"])
def test_stainless_has_no_preheat_and_a_150_interpass_limit(material):
    rec = recommend(material, "estatica", 4.0)
    pre = rec.primary.preheat

    assert pre.status == "no_requerido"
    assert pre.minimum_c.minimum is None and pre.minimum_c.reason
    assert span(pre.interpass_max_c) == (None, 150.0)
    expected = "E308L" if material == "ss_304l" else "E316L"
    assert rec.primary.designation == expected
    gmaw = option(rec, expected.replace("E", "ER", 1))
    assert gmaw.process == "GMAW"
    assert NO_DATA in gmaw.parameters.amperage_a.reason


@pytest.mark.parametrize("material", ["al_6061_t6", "al_5083"])
def test_aluminium_preheat_is_not_required_with_a_120_c_15_min_limit(material):
    pre = recommend(material, "estatica", 6.0).primary.preheat

    assert pre.status == "no_requerido"
    assert pre.minimum_c.minimum is None and pre.minimum_c.reason
    assert span(pre.application_max_c) == (None, 120.0)
    assert span(pre.application_max_minutes) == (None, 15.0)
    assert span(pre.interpass_max_c) == (None, 120.0)
    assert pre.minimum_c.confidence is None or pre.minimum_c.confidence is Confidence.SECUNDARIO


@pytest.mark.parametrize("load,primary,alt", [("dinamica", "ER5356", "ER4043"), ("estructural", "ER5356", "ER4043"), ("estatica", "ER4043", "ER5356")])
def test_6061_filler_by_load(load, primary, alt):
    rec = recommend("al_6061_t6", load, 6.0)

    assert rec.primary.designation == primary
    assert designations(rec)[1:] == [alt]


@pytest.mark.parametrize("load", ["estatica", "dinamica", "estructural"])
@pytest.mark.parametrize("thickness", [1.6, 6.0, 25.0, 100.0])
def test_5083_never_recommends_er4043_and_warns_against_it(load, thickness):
    rec = recommend("al_5083", load, thickness)

    assert rec.primary.designation == "ER5183"
    assert designations(rec)[1:] == ["ER5356"]
    assert "ER4043" not in designations(rec)
    warning = next(w for w in rec.warnings if w.code == "EVITAR_ER4043_5083")
    assert "ER4043" in warning.text


@pytest.mark.parametrize("load,primary,alt", [("dinamica", "ENiFe-CI", "ENi-CI"), ("estructural", "ENiFe-CI", "ENi-CI"), ("estatica", "ENi-CI", "ENiFe-CI")])
def test_cast_iron_filler_by_load(load, primary, alt):
    rec = recommend("fundicion_gris", load, 10.0)

    assert rec.primary.designation == primary
    assert designations(rec)[1:] == [alt]
    assert rec.primary.confidence is Confidence.VERIFICADO


def test_cast_iron_preheat_by_thickness():
    thin = recommend("fundicion_gris", "estatica", 6.0).primary.preheat
    thick = recommend("fundicion_gris", "estatica", 6.01).primary.preheat

    assert thin.status == "ambiente"
    assert thin.minimum_c.minimum is None and thin.minimum_c.reason
    assert thick.status == "requerido"
    assert span(thick.minimum_c) == (300.0, 330.0)


@pytest.mark.parametrize("thickness", [4.0, 12.0])
def test_cast_iron_always_warns_about_the_source_discrepancy(thickness):
    rec = recommend("fundicion_gris", "estatica", thickness)
    warning = next(w for w in rec.warnings if w.code == "PRECALENTAMIENTO_DISCREPANTE")
    assert "250" in warning.text


def test_cast_iron_dynamic_load_warns_and_requires_a_qualified_wps():
    static = recommend("fundicion_gris", "estatica", 12.0)
    dynamic = recommend("fundicion_gris", "dinamica", 12.0)

    assert static.requires_qualified_wps is False
    assert "FUNDICION_CARGA_DINAMICA" not in codes(static.warnings)
    assert dynamic.requires_qualified_wps is True
    assert "FUNDICION_CARGA_DINAMICA" in codes(dynamic.warnings)


# --- Electrode diameter -------------------------------------------------------


@pytest.mark.parametrize(
    "thickness,diameter",
    [(2.0, 2.4), (3.19, 2.4), (3.2, 3.2), (5.0, 3.2), (6.4, 3.2), (6.41, 4.0), (20.0, 4.0)],
)
def test_electrode_diameter_by_thickness(thickness, diameter):
    rec = recommend("astm_a572_50", "dinamica", thickness)
    d = rec.primary.parameters.diameter_mm

    assert d.minimum == d.maximum == diameter
    assert d.confidence is Confidence.SECUNDARIO
    assert d.source_ids


def test_e6010_falls_back_to_the_largest_diameter_with_data_and_says_so():
    rec = recommend("astm_a36", "estatica", 10.0)
    params = option(rec, "E6010").parameters

    assert params.diameter_mm.minimum == 3.2
    assert span(params.amperage_a) == (75.0, 125.0)
    assert any("4.0" in note and "3.2" in note for note in params.notes)


# --- Golden electrical values (docs/investigacion_fase2.md 2.4 and 2.5) ---------


@pytest.mark.parametrize(
    "thickness,diameter,amps,volts",
    [
        (2.0, 2.4, (80.0, 110.0), (25.0, 28.0)),
        (5.0, 3.2, (110.0, 140.0), (25.0, 28.0)),
        (10.0, 4.0, (140.0, 200.0), (25.0, 28.0)),
    ],
)
def test_e7018_golden_values_voltage_is_the_ufgs_span(thickness, diameter, amps, volts):
    params = option(recommend("astm_a572_50", "dinamica", thickness), "E7018").parameters

    assert params.diameter_mm.minimum == diameter
    assert span(params.amperage_a) == amps
    assert span(params.voltage_v) == volts
    assert params.amperage_a.confidence is Confidence.VERIFICADO
    assert params.voltage_v.confidence is Confidence.VERIFICADO
    assert params.voltage_v.source_ids == ("ufgs_05090a",)  # one source per span
    assert params.current == "AC / DC+"
    note = " ".join(params.notes)
    assert "ESAB" in note and "UFGS" in note
    assert ("±2 V" in note) is (diameter != 3.2)


def test_e7018_note_mentions_the_manufacturer_variance():
    params = recommend("astm_a572_50", "dinamica", 5.0).primary.parameters
    assert "Conarc" in " ".join(params.notes)
    assert "prevalece" in " ".join(params.notes)


@pytest.mark.parametrize(
    "thickness,diameter,amps",
    [(2.0, 2.4, (70.0, 90.0)), (4.0, 3.2, (90.0, 125.0))],
)
def test_e6013_golden_values(thickness, diameter, amps):
    params = recommend("astm_a36", "estatica", thickness).primary.parameters

    assert params.diameter_mm.minimum == diameter
    assert span(params.amperage_a) == amps
    assert span(params.voltage_v) == (22.0, 26.0)
    assert params.current == "AC / DC−"


def test_e6013_voltage_gets_the_two_volt_note_off_3_2_mm():
    notes = " ".join(recommend("astm_a36", "estatica", 2.0).primary.parameters.notes)
    assert "±2 V" in notes
    notes_32 = " ".join(recommend("astm_a36", "estatica", 4.0).primary.parameters.notes)
    assert "±2 V" not in notes_32


def test_e6010_golden_values():
    params = option(recommend("astm_a36", "estatica", 2.0), "E6010").parameters

    assert params.diameter_mm.minimum == 2.4
    assert span(params.amperage_a) == (50.0, 75.0)
    assert span(params.voltage_v) == (28.0, 32.0)
    assert params.current == "DC+"


def test_e7018_1_shares_the_esab_7018_1_prime_data():
    params = recommend("astm_a36", "estatica", 5.0, low_temperature_service=True).primary.parameters
    assert span(params.amperage_a) == (110.0, 140.0)


@pytest.mark.parametrize(
    "thickness,wire,transfer,gas,volts,amps",
    [
        (2.0, 0.8, "cortocircuito", "CO2", (17.0, 22.0), (35.0, 130.0)),
        (3.2, 0.8, "cortocircuito", "CO2", (17.0, 22.0), (35.0, 130.0)),
        (3.21, 0.9, "cortocircuito", "CO2", (18.0, 22.0), (80.0, 175.0)),
        (6.4, 0.9, "cortocircuito", "CO2", (18.0, 22.0), (80.0, 175.0)),
        (6.41, 1.2, "spray", "90/10 Ar/CO2", (27.0, 30.0), (285.0, 340.0)),
        (20.0, 1.2, "spray", "90/10 Ar/CO2", (27.0, 30.0), (285.0, 340.0)),
    ],
)
def test_er70s6_golden_values_by_thickness(thickness, wire, transfer, gas, volts, amps):
    params = option(recommend("astm_a36", "dinamica", thickness), "ER70S-6").parameters

    assert params.diameter_mm.minimum == wire
    assert params.diameter_mm.confidence is Confidence.PRACTICA_GENERAL
    assert params.transfer == transfer
    assert params.shielding_gas == gas
    assert span(params.voltage_v) == volts
    assert span(params.amperage_a) == amps
    # Wire and transfer are picked by thickness (trade practice): so is the ceiling.
    assert params.amperage_a.confidence is Confidence.PRACTICA_GENERAL
    assert params.voltage_v.confidence is Confidence.PRACTICA_GENERAL
    assert "lincoln_superarc_l56" in params.amperage_a.source_ids
    assert params.current == "DC+"


def test_er70s6_spray_note_about_position_and_lack_of_fusion():
    notes = " ".join(option(recommend("astm_a36", "dinamica", 10.0), "ER70S-6").parameters.notes)
    assert "plana" in notes and "horizontal" in notes
    assert "falta de fusión" in notes
    assert "práctica general" in notes.lower()


@pytest.mark.parametrize(
    "material,designation,thickness,amps,volts",
    [
        ("ss_304l", "E308L", 2.0, (50.0, 90.0), 31.0),
        ("ss_304l", "E308L", 4.0, (70.0, 130.0), 31.0),
        ("ss_304l", "E308L", 8.0, (90.0, 180.0), 32.0),
        ("ss_316l", "E316L", 2.0, (45.0, 90.0), 29.0),
        ("ss_316l", "E316L", 4.0, (60.0, 125.0), 30.0),
        ("ss_316l", "E316L", 8.0, (70.0, 190.0), 32.0),
    ],
)
def test_stainless_electrode_golden_values(material, designation, thickness, amps, volts):
    rec = recommend(material, "estatica", thickness)
    params = rec.primary.parameters

    assert rec.primary.designation == designation
    assert span(params.amperage_a) == amps
    assert params.voltage_v.minimum == params.voltage_v.maximum == volts
    assert params.voltage_v.typical is True
    assert params.current == "AC / DC+"


@pytest.mark.parametrize(
    "load,designation,thickness,amps,volts",
    [
        ("estatica", "ENi-CI", 2.0, (55.0, 110.0), 21.0),
        ("estatica", "ENi-CI", 4.0, (80.0, 140.0), 20.0),
        ("estatica", "ENi-CI", 8.0, (100.0, 190.0), 19.0),
        ("dinamica", "ENiFe-CI", 2.0, (60.0, 100.0), 22.0),
        ("dinamica", "ENiFe-CI", 4.0, (80.0, 150.0), 23.0),
        ("dinamica", "ENiFe-CI", 8.0, (100.0, 200.0), 23.0),
    ],
)
def test_cast_iron_electrode_golden_values(load, designation, thickness, amps, volts):
    rec = recommend("fundicion_gris", load, thickness)
    params = rec.primary.parameters

    assert rec.primary.designation == designation
    assert span(params.amperage_a) == amps
    assert params.voltage_v.minimum == params.voltage_v.maximum == volts


# --- Aluminium GMAW (Hobart, pure argon, DC+) ---------------------------------


@pytest.mark.parametrize(
    "thickness,tabulated,wire,amps,volts",
    [
        (1.6, 1.6, 0.9, 90.0, 23.0),
        (3.2, 3.2, 0.9, 130.0, 24.0),
        (6.4, 6.4, 0.9, 170.0, 25.0),
        (9.5, 9.5, 1.2, 220.0, 27.0),
        (12.7, 12.7, 1.6, 260.0, 28.0),
        (19.1, 19.1, 1.6, 280.0, 29.0),
        (25.4, 25.4, 1.6, 300.0, 30.0),
        (1.9, 1.6, 0.9, 90.0, 23.0),
        (2.0, 1.6, 0.9, 90.0, 23.0),  # equidistant -> thinner (cooler) row
        (2.1, 2.4, 1.2, 110.0, 25.0),  # nearer to 2.4 than to 1.6
        (10.0, 9.5, 1.2, 220.0, 27.0),
    ],
)
def test_aluminium_4xxx_column_for_er4043(thickness, tabulated, wire, amps, volts):
    rec = recommend("al_6061_t6", "estatica", thickness)
    params = rec.primary.parameters

    assert rec.primary.designation == "ER4043"
    assert params.tabulated_thickness_mm == tabulated
    assert params.diameter_mm.minimum == wire
    assert params.amperage_a.minimum == params.amperage_a.maximum == amps
    assert params.amperage_a.typical is True
    assert params.voltage_v.minimum == params.voltage_v.maximum == volts
    assert params.voltage_v.typical is True
    assert params.shielding_gas == "Ar puro"
    assert params.current == "DC+"
    assert f"{tabulated:g}" in " ".join(params.notes)


@pytest.mark.parametrize(
    "thickness,amps,volts",
    [(1.6, 100.0, 21.0), (3.2, 140.0, 22.0), (6.4, 180.0, 23.0), (9.5, 230.0, 25.0), (25.4, 310.0, 28.0)],
)
def test_aluminium_5xxx_column_for_er5356_and_er5183(thickness, amps, volts):
    for material, load in (("al_6061_t6", "dinamica"), ("al_5083", "estatica")):
        params = recommend(material, load, thickness).primary.parameters
        assert params.amperage_a.minimum == amps
        assert params.voltage_v.minimum == volts


def test_aluminium_alternative_uses_its_own_column():
    rec = recommend("al_6061_t6", "estatica", 3.2)
    assert rec.primary.parameters.amperage_a.minimum == 130.0  # ER4043 -> 4xxx
    assert option(rec, "ER5356").parameters.amperage_a.minimum == 140.0  # 5xxx


def test_aluminium_equidistant_thickness_picks_the_thinner_row():
    # 4.8 mm is exactly between the tabulated 3.2 and 6.4 mm rows.
    params = recommend("al_6061_t6", "estatica", 4.8).primary.parameters
    assert params.tabulated_thickness_mm == 3.2
    assert any("empate" in note.lower() for note in params.notes)


def test_aluminium_other_tabulated_wires_are_listed_in_the_note():
    params = recommend("al_6061_t6", "estatica", 6.4).primary.parameters
    note = " ".join(params.notes)
    assert "1.2" in note and "1.6" in note


@pytest.mark.parametrize("thickness", [1.5, 1.59, 25.41, 30.0, 300.0])
def test_aluminium_outside_the_hobart_table_returns_null_with_a_reason(thickness):
    params = recommend("al_6061_t6", "estatica", thickness).primary.parameters

    assert params.amperage_a.minimum is None
    assert params.voltage_v.minimum is None
    assert params.tabulated_thickness_mm is None
    assert "25.4" in params.amperage_a.reason or "1.6" in params.amperage_a.reason
    assert NO_DATA in params.amperage_a.reason


# --- Process advice -------------------------------------------------------------


def test_base_advice_is_always_present():
    for material in ("astm_a36", "ss_304l", "al_5083", "fundicion_gris"):
        rec = recommend(material, "estatica", 10.0)
        assert "LIMPIEZA_ZONA" in codes(rec.process_advice)
        assert "SIN_SOLVENTES_CLORADOS" in codes(rec.process_advice)
        zone = next(i for i in rec.process_advice if i.code == "LIMPIEZA_ZONA")
        assert "50 mm" in zone.text
        assert rec.disclaimer and "WPS" in rec.disclaimer


def test_dedicated_brush_for_stainless_and_aluminium_only():
    for material in ("ss_304l", "ss_316l", "al_6061_t6", "al_5083"):
        assert "CEPILLO_EXCLUSIVO" in codes(recommend(material, "estatica", 10.0).process_advice)
    for material in ("astm_a36", "fundicion_gris", "aisi_4140"):
        assert "CEPILLO_EXCLUSIVO" not in codes(recommend(material, "estatica", 10.0).process_advice)


def test_low_hydrogen_storage_advice_follows_the_electrode():
    e7018 = recommend("astm_a572_50", "dinamica", 10.0)
    item = next(i for i in e7018.process_advice if i.code == "BAJO_HIDROGENO_ALMACENAMIENTO")
    assert "120" in item.text and "150" in item.text
    assert "340" in item.text and "400" in item.text
    assert "302" in item.text
    assert item.confidence is Confidence.VERIFICADO
    assert "lincoln_mc22_140" in item.source_ids

    for material in ("al_6061_t6", "ss_304l", "fundicion_gris"):
        assert "BAJO_HIDROGENO_ALMACENAMIENTO" not in codes(
            recommend(material, "estatica", 10.0).process_advice
        )


def test_low_hydrogen_storage_for_other_low_hydrogen_electrodes_defers_to_the_maker():
    item = next(
        i
        for i in recommend("astm_a514", "estatica", 10.0).process_advice
        if i.code == "BAJO_HIDROGENO_ALMACENAMIENTO"
    )
    assert "fabricante" in item.text
    assert "340" not in item.text


def test_cellulosic_electrodes_are_not_redried():
    assert "E6010_SIN_REACONDICIONAR" in codes(recommend("astm_a36", "estatica", 4.0).process_advice)
    assert "E6010_SIN_REACONDICIONAR" not in codes(recommend("astm_a36", "dinamica", 4.0).process_advice)


def test_dynamic_load_explains_the_low_hydrogen_rationale():
    assert "CARGA_DINAMICA_BAJO_HIDROGENO" in codes(recommend("astm_a36", "dinamica", 10.0).process_advice)
    assert "CARGA_DINAMICA_BAJO_HIDROGENO" not in codes(recommend("astm_a36", "estatica", 10.0).process_advice)
    assert "CARGA_DINAMICA_BAJO_HIDROGENO" not in codes(recommend("al_6061_t6", "dinamica", 10.0).process_advice)


def test_galvanised_material_adds_the_fume_advice():
    assert "GALVANIZADO" in codes(recommend("astm_a36", "estatica", 10.0, galvanized=True).process_advice)
    assert "GALVANIZADO" not in codes(recommend("astm_a36", "estatica", 10.0).process_advice)


def test_cast_iron_technique_advice():
    item = next(
        i
        for i in recommend("fundicion_gris", "estatica", 10.0).process_advice
        if i.code == "FUNDICION_TECNICA"
    )
    text = item.text.lower()
    assert "cordones cortos" in text and "martill" in text and "enfri" in text
    assert item.confidence is Confidence.PRACTICA_GENERAL


# --- Contaminant ordering ------------------------------------------------------


def test_oil_requires_degreasing_before_any_brushing():
    rec = recommend("astm_a36", "estatica", 10.0, contaminant="ACEITE")
    ids = codes(rec.process_advice)

    assert ids[0] == "LIMPIEZA_ACEITE"
    assert rec.process_advice[0].severity == "critico"
    text = rec.process_advice[0].text.lower()
    assert "antes" in text and "cepill" in text and "solvente" in text
    zone = next(i for i in rec.process_advice if i.code == "LIMPIEZA_ZONA")
    assert zone.severity == "critico"
    assert ids.index("LIMPIEZA_ACEITE") < ids.index("LIMPIEZA_ZONA")
    brush_positions = [n for n, i in enumerate(rec.process_advice) if "cepill" in i.text.lower() and i.code != "LIMPIEZA_ACEITE"]
    assert all(n > 0 for n in brush_positions)


def test_oil_on_stainless_still_degreases_before_the_dedicated_brush():
    ids = codes(recommend("ss_304l", "estatica", 4.0, contaminant="ACEITE").process_advice)
    assert ids.index("LIMPIEZA_ACEITE") < ids.index("CEPILLO_EXCLUSIVO")


def test_rust_requires_deep_mechanical_cleaning_to_bright_metal():
    rec = recommend("astm_a36", "estatica", 10.0, contaminant="OXIDO")

    first = rec.process_advice[0]
    assert first.code == "LIMPIEZA_OXIDO"
    assert first.severity == "critico"
    assert "metal brillante" in first.text
    assert "LIMPIEZA_ACEITE" not in codes(rec.process_advice)
    zone = next(i for i in rec.process_advice if i.code == "LIMPIEZA_ZONA")
    assert zone.severity == "critico"


def test_without_a_contaminant_cleaning_is_not_escalated():
    rec = recommend("astm_a36", "estatica", 10.0)
    zone = next(i for i in rec.process_advice if i.code == "LIMPIEZA_ZONA")

    assert zone.severity != "critico"
    assert rec.process_advice[0].code == "LIMPIEZA_ZONA"
    assert "LIMPIEZA_ACEITE" not in codes(rec.process_advice)
    assert "LIMPIEZA_OXIDO" not in codes(rec.process_advice)


# --- Sources ----------------------------------------------------------------------


def test_sources_are_resolved_with_titles_and_optional_urls():
    rec = recommend("astm_a36", "estatica", 10.0)
    by_id = {s.id: s for s in rec.sources}

    assert "ufc_3_320_01a" in by_id
    assert by_id["ufc_3_320_01a"].url.startswith("https://")
    assert by_id["ufc_3_320_01a"].title
    assert "ufgs_05090a" in by_id
    assert "fabricator_heat_treatable" not in by_id


def test_a_source_without_a_preserved_url_has_null_url():
    rec = recommend("fundicion_gris", "estatica", 10.0)
    esab = next(s for s in rec.sources if s.id == "esab_ok_92_18")
    assert esab.url is None


def test_every_source_has_a_title_and_a_stable_id():
    from modules.preweld_advisor import SOURCES

    for source_id, source in SOURCES.items():
        assert source.id == source_id
        assert source.title
        assert source.url is None or source.url.startswith("http")


# --- Inputs echoed ----------------------------------------------------------------


def test_inputs_are_echoed_in_the_recommendation():
    rec = recommend(
        "astm_a36",
        "estatica",
        10,
        base_metal_temp_c=5,
        low_temperature_service=False,
        contaminant="OXIDO",
        galvanized=True,
    )
    assert rec.material_id == "astm_a36"
    assert rec.material_label == "ASTM A36"
    assert rec.load == "estatica"
    assert rec.thickness_mm == 10.0
    assert rec.base_metal_temp_c == 5.0
    assert rec.contaminant == "OXIDO"
    assert rec.galvanized is True


def test_operator_facing_text_uses_accented_spanish_load_names():
    rec = recommend("astm_a36", "dinamica", 10.0)
    assert "dinámica" in rec.primary.rationale
    assert "dinamica" not in rec.primary.rationale
    structural = recommend("astm_a36", "estructural", 10.0)
    assert "estructural" in structural.primary.rationale
