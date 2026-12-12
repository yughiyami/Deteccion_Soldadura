"""Text widgets that feed length-limited ficha fields stop at the schema limit (bug 10)."""

from __future__ import annotations

import pytest

from tests.unit import ui_fakes as fk
from ui import ficha_report as report

pytestmark = pytest.mark.unit


def schema_limit(wire_name: str):
    """`max_length` of an `InspectionData` field, read from the API schema (the source of truth)."""
    from api.schemas.ficha import InspectionData

    for item in InspectionData.model_fields[wire_name].metadata:
        if hasattr(item, "max_length"):
            return item.max_length
    return None


def test_every_text_field_limit_matches_the_api_schema():
    text_fields = {
        source: target
        for source, target in {**report._INSPECTION_FIELDS, **report._DICTAMEN_FIELDS}.items()
        if source not in report._NUMERIC
    }

    assert text_fields, "no text field to check"
    for source, target in text_fields.items():
        assert report.max_chars(source) == schema_limit(target), (source, target)


def test_a_field_that_never_reaches_the_server_has_no_limit():
    assert report.max_chars("soldador") is None
    assert report.max_chars("espesor_mm") is None


def test_step_1_inputs_are_capped_at_the_schema_limit():
    at = fk.upload_app(step=1).run()

    assert at.text_input(key="fld_inspector_nombre").max_chars == schema_limit("inspector_name")
    assert at.text_input(key="fld_componente").max_chars == schema_limit("component_id")
    assert at.text_input(key="fld_ubicacion_imperfecciones").max_chars == schema_limit("imperfection_location")
    assert at.text_input(key="fld_alcance_ensayo").max_chars == 4000


def test_step_1_inputs_that_stay_in_the_session_have_no_cap():
    at = fk.upload_app(step=1).run()

    assert not at.text_input(key="fld_soldador").max_chars


def test_the_inspector_observations_are_capped_at_the_schema_limit():
    at = fk.upload_app(step=4, measurements={"vgroove": fk.VGROOVE_OK}, joint_id="J-1").run()

    assert at.text_area(key="dictamen_observations").max_chars == schema_limit("inspector_observations")
