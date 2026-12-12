"""NDT terminology (research doc section 3): indication, not defect."""

from __future__ import annotations

import pytest

from ui import terminology as t

pytestmark = pytest.mark.unit

#: EXACTLY the table of docs/investigacion_fase2.md, section 3.
WELD_TABLE = {
    "Bad Welding": ("Discontinuidad morfológica", None),
    "Crack": ("Fisura", "100"),
    "Excess Reinforcement": ("Exceso de metal de soldadura", "502"),
    "Good Welding": ("Cordón localizado", None),
    "Porosity": ("Porosidad", "2011 / 2012"),
    "Spatters": ("Salpicaduras", "602"),
    "Undercut": ("Mordedura", "5011 / 5012"),
}

SURFACE_CLASSES = [
    "Punching", "Weld_line", "Crescent_gap", "Water_spot", "Oil_spot",
    "Silk_spot", "Inclusion", "Rolled_pit", "Crease", "Waist_folding",
]


@pytest.mark.parametrize("name,expected", WELD_TABLE.items())
def test_weld_classes_follow_the_research_table(name, expected):
    entry = t.describe(name)

    assert (entry.term, entry.iso) == expected


def test_bad_welding_has_no_iso_code_by_client_requirement():
    entry = t.describe("Bad Welding")

    assert entry.iso is None
    assert entry.iso_display == "Sin código"


def test_good_welding_is_not_a_discontinuity():
    entry = t.describe("Good Welding")

    assert entry.kind == t.KIND_WELD_LOCATION
    assert not t.is_indication("Good Welding")
    assert entry.iso_display == "No aplica"


@pytest.mark.parametrize("name", ["Good Welding", "Good Weld"])
def test_good_welding_is_only_a_weld_localisation_never_evidence_of_acceptance(name):
    term = t.describe(name).term.lower()

    assert term == "cordón localizado"
    for claim in ("sin indicaciones", "correcto", "aprob", "acept", "sano", "libre"):
        assert claim not in term


def test_the_localisation_note_says_it_is_not_evidence_of_acceptance():
    note = t.LOCALISATION_NOTE.lower()

    assert "localiz" in note
    assert "no es evidencia de aceptación" in note


@pytest.mark.parametrize("name", [n for n in WELD_TABLE if n != "Good Welding"])
def test_every_other_weld_class_counts_as_an_indication(name):
    assert t.is_indication(name)


@pytest.mark.parametrize("name", SURFACE_CLASSES)
def test_surface_classes_use_spanish_rolled_sheet_terms_without_iso_code(name):
    entry = t.describe(name)

    assert entry.kind == t.KIND_SURFACE
    assert entry.iso is None
    assert entry.term != name and "_" not in entry.term
    assert entry.iso_display == "Sin código"


def test_unknown_classes_are_shown_verbatim_and_never_dropped():
    entry = t.describe("Exotic_Class")

    assert entry.term == "Exotic_Class"
    assert entry.kind == t.KIND_UNKNOWN
    assert t.is_indication("Exotic_Class")


def test_lookup_ignores_surrounding_whitespace_and_case():
    assert t.describe("  crack ").term == "Fisura"


def test_alias_names_of_the_retrained_weld_corpus_map_the_same_way():
    assert t.describe("Good Weld").kind == t.KIND_WELD_LOCATION
    assert t.describe("Bad Weld").term == "Discontinuidad morfológica"


def test_the_raw_output_wording_is_indication_not_defect():
    assert "defecto" not in t.INDICATION_NOTE.lower().replace("no se evaluó", "")
    assert "indicaci" in t.INDICATION_NOTE.lower()
    assert "criterio de aceptación" in t.INDICATION_NOTE.lower()


@pytest.mark.parametrize(
    "verdict,expected",
    [("OXIDO", "Óxido"), ("ACEITE", "Aceite"), ("NO CONCLUYENTE", "No concluyente")],
)
def test_colour_verdicts_are_translated_to_operator_terms(verdict, expected):
    assert t.color_verdict_label(verdict) == expected


def test_an_unknown_colour_verdict_is_shown_verbatim():
    assert t.color_verdict_label("OTRO") == "OTRO"


@pytest.mark.parametrize(
    "backend,expected",
    [("onnx", "ONNX Runtime"), ("pt", "PyTorch"), ("placeholder", "Sin modelo (marcador)")],
)
def test_engine_names(backend, expected):
    assert t.engine_label(backend) == expected
    assert t.engine_label("custom") == "custom"
