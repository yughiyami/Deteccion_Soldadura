"""Formatting and decisions of the pre-weld advisor panel (pure)."""

from __future__ import annotations

import pytest

from ui import advisor_format as f

pytestmark = pytest.mark.unit


def m(minimum=None, maximum=None, unit="A", typical=False, reason=None, confidence="verificado"):
    return {"unit": unit, "minimum": minimum, "maximum": maximum, "typical": typical,
            "reason": reason, "confidence": confidence, "source_ids": [], "note": None}


WIDGETS = {
    "adv_material": "astm_a36", "adv_load": "dinamica", "adv_thickness": 10, "adv_temp_unknown": True,
    "adv_temp": 20.0, "adv_lowtemp": False, "adv_galvanized": False, "adv_contaminant": "NINGUNO",
}


def test_the_request_is_rebuilt_from_the_saved_widget_values():
    assert f.request_from_widgets(WIDGETS) == {
        "material": "astm_a36", "load": "dinamica", "thickness_mm": 10.0, "base_metal_temp_c": None,
        "low_temperature_service": False, "contaminant": None, "galvanized": False,
    }


def test_a_known_temperature_and_contaminant_are_kept():
    widgets = {**WIDGETS, "adv_temp_unknown": False, "adv_temp": 5.0, "adv_contaminant": "OXIDO"}

    request = f.request_from_widgets(widgets)

    assert request["base_metal_temp_c"] == 5.0
    assert request["contaminant"] == "OXIDO"


def test_incomplete_saved_widgets_give_no_request():
    assert f.request_from_widgets({}) is None
    assert f.request_from_widgets({"adv_material": "astm_a36"}) is None


def test_a_range_shows_both_bounds_and_the_unit():
    assert f.format_measure(m(140, 200)) == "140 – 200 A"
    assert f.format_measure(m(23.2, 28.0, "V")) == "23.2 – 28 V"


def test_equal_bounds_show_a_single_value():
    assert f.format_measure(m(4.0, 4.0, "mm")) == "4 mm"


def test_a_typical_value_is_marked_approximate():
    assert f.format_measure(m(150, 150, typical=True)) == "aprox. 150 A"
    assert f.format_measure(m(150, None, typical=True)) == "aprox. 150 A"


def test_one_sided_values_state_the_direction():
    assert f.format_measure(m(350, None, "°C")) == "≥ 350 °C"
    assert f.format_measure(m(None, 150, "°C")) == "≤ 150 °C"


def test_a_null_measure_shows_its_reason_never_zero_or_blank():
    shown = f.format_measure(m(reason="E10018-D2: sin dato verificado; usar la ficha del fabricante"))

    assert shown == "E10018-D2: sin dato verificado; usar la ficha del fabricante"
    assert f.is_missing(m(reason="x")) is True


def test_a_null_measure_without_reason_still_says_something():
    shown = f.format_measure(m())

    assert shown and shown not in {"0", "—"}
    assert "sin dato" in shown.lower()


def test_zero_is_a_value_not_a_missing_one():
    assert f.format_measure(m(0, 0, "°C")) == "0 °C"
    assert f.is_missing(m(0, 0)) is False


@pytest.mark.parametrize(
    "key,label",
    [("verificado", "Verificado"), ("secundario", "Secundario"),
     ("practica_general", "Práctica general"), (None, "Sin dato")],
)
def test_confidence_labels(key, label):
    assert f.confidence_label(key) == label


def test_confidence_is_shown_with_a_text_marker_not_only_colour():
    assert f.confidence_marker("verificado") != f.confidence_marker("practica_general")


@pytest.mark.parametrize(
    "severity,label",
    [("critico", "Crítico"), ("precaucion", "Precaución"), ("info", "Información")],
)
def test_severity_labels(severity, label):
    assert f.severity_label(severity) == label


def test_items_are_ordered_by_severity():
    items = [{"severity": "info"}, {"severity": "critico"}, {"severity": "precaucion"}]

    assert [i["severity"] for i in f.sort_by_severity(items)] == ["critico", "precaucion", "info"]


RESULT = {
    "material_label": "ASTM A36",
    "thickness_mm": 10.0,
    "primary": {"designation": "E7018", "process": "SMAW"},
}


def test_the_ficha_update_fills_only_traceability_fields_never_measured_values():
    update = f.ficha_update(RESULT)

    assert set(update) == {"material_base", "consumible", "proceso"}
    assert update["proceso"] == "SMAW"
    assert update["consumible"] == "E7018"
    assert "ASTM A36" in update["material_base"] and "10" in update["material_base"]
    assert "voltaje" not in update and "amperaje" not in update


INPUTS = {
    "material": "astm_a36", "load": "dinamica", "thickness_mm": 10.0,
    "base_metal_temp_c": None, "low_temperature_service": False,
    "contaminant": None, "galvanized": False,
}


def test_identical_inputs_are_not_stale():
    assert f.is_stale(dict(INPUTS), dict(INPUTS)) is False


@pytest.mark.parametrize(
    "change",
    [{"thickness_mm": 12.0}, {"material": "aisi_4140"}, {"load": "estatica"},
     {"base_metal_temp_c": 5.0}, {"low_temperature_service": True},
     {"contaminant": "OXIDO"}, {"galvanized": True}],
)
def test_any_changed_input_makes_the_recommendation_stale(change):
    assert f.is_stale({**INPUTS, **change}, dict(INPUTS)) is True


def test_no_previous_inputs_means_nothing_to_be_stale_against():
    assert f.is_stale(dict(INPUTS), None) is False


def test_cited_sources_are_resolved_in_order_and_deduplicated():
    sources = [{"id": "a", "title": "A", "url": "https://a"}, {"id": "b", "title": "B", "url": None}]

    assert f.cited(sources, ["b", "a", "b", "zzz"]) == [sources[1], sources[0]]


def test_source_links_only_allow_http_schemes():
    assert f.safe_url("https://x.org/a") == "https://x.org/a"
    assert f.safe_url("javascript:alert(1)") is None
    assert f.safe_url(None) is None
