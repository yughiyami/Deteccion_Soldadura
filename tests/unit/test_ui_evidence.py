"""The dictamen, the PDF and the electrical precaution must follow the current evidence.

Bug 2: a confirmed dictamen is only valid for the evidence it was confirmed against.
Bug 3: a built PDF is stale once that evidence changes.
Bug 5: the electrical precaution must not use a stale advisor result.
"""

from __future__ import annotations

import pytest

from tests.unit import ui_fakes as fk
from ui import dictamen
from ui import ficha_report as report
from ui import state as ui_state

pytestmark = pytest.mark.unit

REJECTED = {**fk.VGROOVE_OK, "measurement_id": "M-9", "verdict": "RECHAZADO", "fired_rules": ["x"]}


def session(**overrides):
    ficha = ui_state.new_ficha()
    ficha["joint_id"] = "J-1"
    ficha.update(overrides)
    return ficha


# --- the fingerprint (pure) -------------------------------------------------------------


def test_the_fingerprint_is_stable_for_the_same_evidence():
    first = session(measurements={"vgroove": fk.VGROOVE_OK})
    second = session(measurements={"vgroove": dict(fk.VGROOVE_OK, angle_deg=61.0)})

    assert dictamen.evidence_fingerprint(first) == dictamen.evidence_fingerprint(second)


def test_the_fingerprint_changes_with_a_measurement_id_a_verdict_or_a_new_measurement():
    base = dictamen.evidence_fingerprint(session(measurements={"vgroove": fk.VGROOVE_OK}))

    other_id = session(measurements={"vgroove": dict(fk.VGROOVE_OK, measurement_id="M-7")})
    other_verdict = session(measurements={"vgroove": dict(fk.VGROOVE_OK, verdict="RECHAZADO")})
    added = session(measurements={"vgroove": fk.VGROOVE_OK, "contaminant": fk.CONTAMINANT_OK})

    prints = {dictamen.evidence_fingerprint(f) for f in (other_id, other_verdict, added)}
    assert base not in prints and len(prints) == 3


def test_the_fingerprint_includes_the_inferences_the_pdf_prints():
    weld = fk.inference(fk.detection("Crack"), model="weld")
    plain = session(measurements={"vgroove": fk.VGROOVE_OK})
    inspected = session(measurements={"vgroove": fk.VGROOVE_OK}, auto_data={"weld_inference": weld})
    other = session(
        measurements={"vgroove": fk.VGROOVE_OK},
        auto_data={"weld_inference": fk.inference(fk.detection("Porosity"), model="weld")},
    )

    prints = {dictamen.evidence_fingerprint(f) for f in (plain, inspected, other)}
    assert len(prints) == 3


def test_the_image_bytes_are_not_part_of_the_fingerprint():
    weld = fk.inference(fk.detection("Crack"), model="weld")
    with_image = session(auto_data={"weld_inference": weld, "weld_image": b"a"})
    without = session(auto_data={"weld_inference": weld, "weld_image": b"b"})

    assert dictamen.evidence_fingerprint(with_image) == dictamen.evidence_fingerprint(without)


def confirmed(**overrides):
    ficha = session(measurements={"vgroove": fk.VGROOVE_OK}, dictamen=True, **overrides)
    ficha["dictamen_evidence"] = dictamen.evidence_fingerprint(ficha)
    return ficha


def test_a_dictamen_is_confirmed_only_for_the_evidence_it_was_confirmed_against():
    ficha = confirmed()
    assert dictamen.is_confirmed(ficha) and not dictamen.needs_reconfirmation(ficha)

    ficha["measurements"]["vgroove"] = REJECTED

    assert not dictamen.is_confirmed(ficha) and dictamen.needs_reconfirmation(ficha)


def test_a_dictamen_without_a_recorded_fingerprint_is_not_trusted():
    ficha = session(measurements={"vgroove": fk.VGROOVE_OK}, dictamen=True)

    assert not dictamen.is_confirmed(ficha)


def test_an_unconfirmed_dictamen_does_not_need_reconfirmation():
    assert not dictamen.needs_reconfirmation(session())


def test_the_pdf_context_carries_the_dictamen_only_while_it_matches_the_evidence():
    manual = {"veredicto_final": "APROBADO", "observaciones": "Sin hallazgos relevantes."}
    ficha = confirmed(manual_data=manual)
    assert report.build_context(ficha)["inspection"]["inspector_verdict"] == "APROBADO"

    ficha["measurements"]["vgroove"] = REJECTED

    assert "inspector_verdict" not in report.build_context(ficha)["inspection"]
    assert "inspector_observations" not in report.build_context(ficha)["inspection"]


# --- step 4 ----------------------------------------------------------------------------


def step4(api=None, **overrides):
    at = fk.upload_app(api, step=4, measurements={"vgroove": fk.VGROOVE_OK}, joint_id="J-1", **overrides)
    return at.run()


def confirm_verdict(at, verdict="APROBADO"):
    at.selectbox(key="dictamen_verdict").select(verdict).run()
    [b for b in at.button if b.label == "Confirmar dictamen"][0].click()
    return at.run()


def test_a_confirmed_dictamen_is_withdrawn_when_the_measurement_changes():
    at = confirm_verdict(step4())
    assert "Dictamen confirmado: APROBADO" in fk.visible_text(at)

    at.session_state["ficha"]["measurements"]["vgroove"] = REJECTED
    at.run()

    text = fk.visible_text(at)
    assert "Dictamen confirmado" not in text
    assert "debe confirmarse de nuevo" in text.lower()


def test_the_pdf_sent_after_the_evidence_changed_carries_no_dictamen():
    api = fk.FakeApi()
    at = confirm_verdict(step4(api))
    at.session_state["ficha"]["measurements"]["vgroove"] = REJECTED
    at.run()

    fk.click(at, "build_ficha")

    context = [c for c in api.calls if c[0] == "build_ficha"][-1][2]
    assert "inspector_verdict" not in context["inspection"]


def test_confirming_again_restores_the_dictamen():
    at = confirm_verdict(step4())
    at.session_state["ficha"]["measurements"]["vgroove"] = REJECTED
    at.run()

    at = confirm_verdict(at, "RECHAZADO")

    assert "Dictamen confirmado: RECHAZADO" in fk.visible_text(at)
    assert "debe confirmarse de nuevo" not in fk.visible_text(at).lower()


def test_a_new_yolo_inference_withdraws_the_dictamen_too():
    at = confirm_verdict(step4())

    at.session_state["ficha"]["auto_data"]["weld_inference"] = fk.inference(
        fk.detection("Crack"), model="weld"
    )
    at.run()

    assert "Dictamen confirmado" not in fk.visible_text(at)


STALE_NOTE = "no incluye los últimos cambios"


def test_a_pdf_built_before_re_measuring_is_flagged_as_stale():
    at = fk.upload_app(step=4, measurements={"vgroove": fk.VGROOVE_OK}, joint_id="J-1").run()
    fk.click(at, "build_ficha")
    assert at.get("download_button") and STALE_NOTE not in fk.visible_text(at)

    at.session_state["ficha"]["measurements"]["vgroove"] = REJECTED
    at.run()

    assert at.get("download_button")
    assert STALE_NOTE in fk.visible_text(at)


def test_a_pdf_is_not_flagged_while_nothing_changed():
    at = fk.upload_app(step=4, measurements={"vgroove": fk.VGROOVE_OK}, joint_id="J-1").run()
    fk.click(at, "build_ficha")
    at.run()

    assert STALE_NOTE not in fk.visible_text(at)


# --- step 3: the electrical precaution --------------------------------------------------

ADVISOR_WIDGETS = {
    "adv_material": "astm_a36", "adv_load": "dinamica", "adv_thickness": 25.0,
    "adv_temp_unknown": True, "adv_temp": 20.0, "adv_lowtemp": False,
    "adv_galvanized": False, "adv_contaminant": "NINGUNO",
}
ADVISOR_USED = {
    "material": "astm_a36", "load": "dinamica", "thickness_mm": 10.0, "base_metal_temp_c": None,
    "low_temperature_service": False, "contaminant": None, "galvanized": False,
}


def test_the_shared_helper_returns_the_result_only_while_it_matches_the_inputs():
    from ui import advisor_format as fmt

    result = fk.recommendation()
    current = {"result": result, "inputs_used": ADVISOR_USED, "inputs": {**ADVISOR_WIDGETS, "adv_thickness": 10.0}}
    stale = {**current, "inputs": ADVISOR_WIDGETS}

    assert fmt.current_result(current) == result
    assert fmt.current_result(stale) is None
    assert fmt.current_result({}) is None
    assert fmt.current_result({"result": result}) == result


def test_step_3_raises_no_precaution_from_a_stale_advisor_result():
    advisor = {"result": fk.recommendation(), "inputs_used": ADVISOR_USED, "inputs": ADVISOR_WIDGETS}
    at = fk.upload_app(step=3, advisor=advisor, manual_data={"amperaje": 900.0, "voltaje": 90.0}).run()

    assert "fuera del rango recomendado" not in fk.visible_text(at)


def test_step_3_still_raises_the_precaution_for_a_current_advisor_result():
    advisor = {
        "result": fk.recommendation(),
        "inputs_used": ADVISOR_USED,
        "inputs": {**ADVISOR_WIDGETS, "adv_thickness": 10.0},
    }
    at = fk.upload_app(step=3, advisor=advisor, manual_data={"amperaje": 900.0, "voltaje": 90.0}).run()

    assert "fuera del rango recomendado" in fk.visible_text(at)
