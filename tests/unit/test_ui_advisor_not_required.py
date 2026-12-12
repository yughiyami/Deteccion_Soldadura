"""A preheat that is not required must read "No requerido", never "0 °C"."""

from __future__ import annotations

import json

import pytest

from modules.preweld_advisor import recommend
from ui import advisor_format as f
from ui.components import advisor_result

pytestmark = pytest.mark.unit


def payload(material="astm_a36", load="dinamica", thickness=10.0, **kwargs):
    """The real advisor output as the API would serialise it."""
    return json.loads(json.dumps(recommend(material, load, thickness, **kwargs).to_dict()))


def test_the_not_required_minimum_formats_as_its_reason_not_zero():
    minimum = payload()["primary"]["preheat"]["minimum_c"]

    shown = f.format_measure(minimum)

    assert f.is_missing(minimum) is True
    assert "No requiere precalentamiento" in shown
    assert "0 °C" not in shown


def test_the_parameters_table_shows_no_requerido_and_no_zero_degrees():
    html = advisor_result.parameters_table(payload()["primary"])

    assert "No requerido" in html
    assert "No requiere precalentamiento" in html
    assert "0 °C" not in html.replace("10 °C", "").replace("20 °C", "")


def test_the_not_required_row_still_shows_the_confidence_of_its_source():
    html = advisor_result.parameters_table(payload()["primary"])
    row = next(r for r in html.split("<tr>") if "Temperatura mínima de precalentamiento" in r)

    assert "Verificado" in row


def test_a_null_measure_without_confidence_still_shows_a_dash():
    option = payload()["primary"]
    option["preheat"]["minimum_c"]["confidence"] = None
    row = next(
        r
        for r in advisor_result.parameters_table(option).split("<tr>")
        if "Temperatura mínima de precalentamiento" in r
    )

    assert "—" in row


def test_the_alternatives_frame_shows_the_reason_for_a_not_required_option():
    rec = payload()
    frame = advisor_result.alternatives_frame(rec["alternatives"])

    assert frame["Precalentamiento mínimo"].str.contains("No requiere precalentamiento").all()
    assert not frame["Precalentamiento mínimo"].str.fullmatch(r"0(\.0)? °C").any()


def test_a_required_preheat_still_shows_its_value():
    option = payload(thickness=30.0)["primary"]

    assert f.format_measure(option["preheat"]["minimum_c"]) == "≥ 10 °C"
    assert "Requerido" in advisor_result.parameters_table(option)
