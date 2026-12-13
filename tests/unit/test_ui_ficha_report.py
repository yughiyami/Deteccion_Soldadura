"""What the UI sends to the server-side ficha builder (pure, no Streamlit)."""

from __future__ import annotations

import json

import pytest

from tests.unit import ui_fakes as fk
from ui import dictamen
from ui import ficha_report as report
from ui import state as ui_state

pytestmark = pytest.mark.unit


def session(**overrides):
    ficha = ui_state.new_ficha()
    ficha["joint_id"] = "J-1"
    for key, value in overrides.items():
        ficha[key] = value
    return ficha


def test_an_empty_session_produces_an_empty_context():
    context = report.build_context(session())

    assert context == {"inspection": {}, "capture_conditions": {}, "advisor": None, "inferences": []}


def test_the_manual_fields_are_mapped_to_the_wire_names():
    manual = {
        "fabricante_componente": "Talleres Norte S.A.", "organismo_ensayo": "Lab Andino",
        "componente": "Spool 12", "num_junta": "J-07", "proyecto_ot": "OT-4411",
        "material_base": "ASTM A36 / 10 mm", "espesor_mm": 10.0, "tipo_junta": "A tope",
        "proceso": "SMAW", "norma": "ISO 5817", "nivel_calidad": "C",
        "ubicacion_imperfecciones": "Pie del cordón", "alcance_ensayo": "Junta completa",
        "equipos_ensayo": "Cámara", "inspector_nombre": "A. Rojas", "fecha_ensayo": "2026-12-11",
    }

    inspection = report.build_context(session(manual_data=manual))["inspection"]

    assert inspection == {
        "component_manufacturer": "Talleres Norte S.A.", "testing_body": "Lab Andino",
        "component_id": "Spool 12", "joint_number": "J-07", "project_order": "OT-4411",
        "base_material": "ASTM A36 / 10 mm", "thickness_mm": 10.0, "joint_type": "A tope",
        "welding_process": "SMAW", "acceptance_standard": "ISO 5817", "quality_level": "C",
        "imperfection_location": "Pie del cordón", "extent_of_testing": "Junta completa",
        "test_devices": "Cámara", "inspector_name": "A. Rojas", "inspection_date": "2026-12-11",
    }


@pytest.mark.parametrize("empty", ["", "   ", None, 0, 0.0, "No especificada", "No especificado"])
def test_unset_values_and_placeholders_are_not_sent(empty):
    manual = {"soldador": empty, "tipo_junta": empty, "norma": empty, "nivel_calidad": empty,
              "espesor_mm": empty}

    assert report.build_context(session(manual_data=manual))["inspection"] == {}


def test_capture_conditions_keep_a_zero_reading_but_drop_unset_values():
    manual = {"iluminancia_lx": 0.0, "distancia_observacion_mm": None, "angulo_observacion_deg": 45.0}

    conditions = report.build_context(session(manual_data=manual))["capture_conditions"]

    assert conditions == {"illuminance_lx": 0.0, "viewing_angle_deg": 45.0}


def test_the_dictamen_is_sent_only_once_confirmed():
    manual = {"veredicto_final": "RECHAZADO", "observaciones": "Porosidad visible."}

    draft = report.build_context(session(manual_data=manual, dictamen=False))["inspection"]
    ficha = session(manual_data=manual, dictamen=True)
    ficha["dictamen_evidence"] = dictamen.evidence_fingerprint(ficha)
    confirmed = report.build_context(ficha)["inspection"]

    assert "inspector_verdict" not in draft
    assert confirmed["inspector_verdict"] == "RECHAZADO"
    assert confirmed["inspector_observations"] == "Porosidad visible."


def test_inference_responses_are_sent_without_the_image_bytes():
    weld = fk.inference(fk.detection("Crack"), model="weld")
    surface = fk.inference(model="surface")
    auto = {"weld_inference": weld, "weld_image": b"\x89PNG-bytes", "surface_inference": surface,
            "surface_image": b"more-bytes"}

    context = report.build_context(session(auto_data=auto))

    assert [run["model"] for run in context["inferences"]] == ["weld", "surface"]
    json.dumps(context)  # raises on bytes


def test_a_current_advisor_result_is_sent():
    rec = fk.recommendation()
    used = {"material": "astm_a36", "load": "dinamica", "thickness_mm": 10.0,
            "base_metal_temp_c": None, "low_temperature_service": False,
            "contaminant": None, "galvanized": False}
    widgets = {"adv_material": "astm_a36", "adv_load": "dinamica", "adv_thickness": 10.0,
               "adv_temp_unknown": True, "adv_temp": 20.0, "adv_lowtemp": False,
               "adv_galvanized": False, "adv_contaminant": "NINGUNO"}

    context = report.build_context(session(advisor={"result": rec, "inputs_used": used, "inputs": widgets}))

    assert context["advisor"] == rec


def test_a_stale_advisor_result_is_not_sent():
    rec = fk.recommendation()
    used = {"material": "astm_a36", "load": "dinamica", "thickness_mm": 10.0,
            "base_metal_temp_c": None, "low_temperature_service": False,
            "contaminant": None, "galvanized": False}
    widgets = {"adv_material": "astm_a36", "adv_load": "dinamica", "adv_thickness": 25.0,
               "adv_temp_unknown": True, "adv_temp": 20.0, "adv_lowtemp": False,
               "adv_galvanized": False, "adv_contaminant": "NINGUNO"}

    context = report.build_context(session(advisor={"result": rec, "inputs_used": used, "inputs": widgets}))

    assert context["advisor"] is None


def test_an_advisor_result_without_saved_widgets_is_trusted():
    rec = fk.recommendation()

    context = report.build_context(session(advisor={"result": rec, "inputs_used": {"material": "x"}}))

    assert context["advisor"] == rec


def test_the_context_is_json_serialisable():
    ficha = session(
        manual_data={"tipo_junta": "A tope", "iluminancia_lx": 120.0},
        auto_data={"weld_inference": fk.inference(fk.detection("Crack"), model="weld")},
        advisor={"result": fk.recommendation()},
    )

    json.dumps(report.build_context(ficha))
