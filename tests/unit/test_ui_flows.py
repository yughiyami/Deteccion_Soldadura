"""Streamlit AppTest flows against a fake ApiClient (no server, no network).

AppTest cannot drive `st.file_uploader`, so flows that start from an upload
preload the session with the API response they would have produced.
"""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from tests.unit import ui_fakes as fk
from ui import state as ui_state
from ui.api_client import ApiError

pytestmark = pytest.mark.unit


def make_app(api=None, *, step=1, measurements=None, auto=None, manual=None, advisor=None):
    at = AppTest.from_file(fk.APP_PATH, default_timeout=30)
    ficha = ui_state.new_ficha()
    ficha["step"] = step
    ficha["measurements"] = measurements or {}
    ficha["auto_data"] = auto or {}
    ficha["manual_data"] = manual or {}
    ficha["advisor"] = advisor or {}
    if measurements:
        ficha["joint_id"] = "J-1"
    at.session_state["ficha"] = ficha
    at.session_state["api_client"] = api or fk.FakeApi()
    return at.run()


def page_text(at) -> str:
    """Every piece of visible text and markup on the page."""
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption]
    for group in (at.info, at.warning, at.error, at.success):
        parts += [e.value for e in group]
    return "\n".join(parts)


def labels(at):
    return [b.label for b in at.button]


# --- every step renders -------------------------------------------------------------


@pytest.mark.parametrize("step", [1, 2, 3, 4])
def test_each_step_renders_without_exception(step):
    at = make_app(step=step)

    assert not at.exception
    assert "Consola de inspección de soldadura" in [t.value for t in at.title]


@pytest.mark.parametrize("step", [1, 2, 3, 4])
def test_each_step_renders_with_results_loaded(step):
    at = make_app(
        step=step,
        measurements={"vgroove": fk.VGROOVE_OK},
        auto={"weld_inference": fk.inference(fk.detection("Crack"), model="weld"),
              "surface_inference": fk.inference(fk.detection("Oil_spot", analysis=fk.color_analysis()))},
        advisor={"result": fk.recommendation(), "inputs_used": None},
    )

    assert not at.exception


def test_the_step_indicator_marks_the_current_step_and_uses_the_new_names():
    text = page_text(make_app(step=3))

    assert 'aria-current="step"' in text
    for name in ("1. Trazabilidad y pre-soldeo", "2. Inspección", "3. Evaluación", "4. Dictamen e informe"):
        assert name in text


def test_the_sidebar_shows_system_status_and_navigates_between_steps():
    at = make_app(step=1)

    side = "\n".join(e.value for e in at.sidebar.markdown)
    assert "Conectada" in side and "Cargados" in side

    at.sidebar.button(key="nav_3").click().run()
    assert at.session_state["ficha"]["step"] == 3
    assert not at.exception


def test_no_stale_slice_caption_and_no_deprecated_full_width_flag():
    for step in (1, 2, 3, 4):
        assert "Slice 4b" not in page_text(make_app(step=step))
    from pathlib import Path

    for path in [Path("app.py"), *Path("ui").rglob("*.py")]:
        assert "use_container_width" not in path.read_text(encoding="utf-8"), path


# --- API down ------------------------------------------------------------------------


@pytest.mark.parametrize("step", [1, 2, 3, 4])
def test_every_step_survives_an_unreachable_api(step):
    at = make_app(fk.FakeApi(down=True), step=step, measurements={"vgroove": fk.VGROOVE_OK})

    assert not at.exception


def test_an_unreachable_api_is_reported_in_the_sidebar_and_the_advisor_degrades():
    at = make_app(fk.FakeApi(down=True), step=1)

    side = "\n".join(e.value for e in at.sidebar.markdown)
    assert "Sin conexión" in side and "No disponibles" in side
    assert "Asistente no disponible" in page_text(at)
    assert "adv_calculate" not in [b.key for b in at.button]


def test_gauges_without_limits_show_the_value_without_bands_and_say_so():
    at = make_app(fk.FakeApi(criteria=None), step=3, measurements={"vgroove": fk.VGROOVE_OK})

    text = page_text(at)
    assert "Límites de aceptación no disponibles" in text
    assert "60.0" in text and "2.50" in text
    assert "ndt-band" not in text


# --- gauges and limits come from the API --------------------------------------------


def test_gauges_use_the_limits_the_api_returned():
    criteria = {**fk.CRITERIA, "vgroove": {
        **fk.CRITERIA["vgroove"],
        "angle_deg": {"minimum": 50.0, "maximum": 70.0, "unit": "°", "upper_inclusive": True},
    }}
    text = page_text(make_app(fk.FakeApi(criteria=criteria), step=3, measurements={"vgroove": fk.VGROOVE_OK}))

    assert 'class="ndt-band"' in text
    assert "50 – 70°" in text
    assert "55 – 65°" not in text


def test_a_rejected_joint_shows_the_fired_rules_and_a_text_state():
    rejected = {**fk.VGROOVE_OK, "verdict": "RECHAZADO", "angle_deg": 80.0,
                "fired_rules": ["included angle out of AWS D1.1 range (55-65°)"]}
    text = page_text(make_app(step=3, measurements={"vgroove": rejected}))

    assert "RECHAZADO" in text and "Ángulo incluido fuera del rango AWS D1.1 (55-65°)" in text
    assert "included angle out of AWS D1.1 range" not in text
    assert "Sobre el límite superior" in text


# --- NO MEDIBLE verbatim ------------------------------------------------------------


@pytest.mark.parametrize("step", [2, 3])
def test_no_medible_prints_the_module_cause_verbatim(step):
    text = page_text(make_app(step=step, measurements={"vgroove": fk.VGROOVE_NO_MEDIBLE}))

    assert "NO MEDIBLE" in text
    assert fk.VGROOVE_NO_MEDIBLE["cause"] in text
    assert "Intentos de recaptura usados: 0 de 3" in text


def test_a_cause_the_ui_has_never_seen_still_reaches_the_operator_escaped():
    odd = {**fk.VGROOVE_NO_MEDIBLE, "cause": "Causa nueva <script>alert(1)</script> del módulo"}
    text = page_text(make_app(step=3, measurements={"vgroove": odd}))

    assert "<script>" not in text
    assert "Causa nueva &lt;script&gt;alert(1)&lt;/script&gt; del módulo" in text


# --- colour filter ---------------------------------------------------------------------


def test_a_contradicted_stain_is_prominent_and_keeps_the_yolo_class_visible():
    auto = {"surface_inference": fk.inference(
        fk.detection("Oil_spot", 0.7, analysis=fk.color_analysis("OXIDO", "CONTRADICHO")))}
    at = make_app(step=1, auto=auto)

    text = page_text(at)
    assert "CONTRADICHO" in text
    assert 'class="ndt-banner fail"' in text  # the strongest treatment
    assert "Oil_spot" in text and "Mancha de aceite" in text
    assert "Evidencia de color únicamente; umbrales provisionales." in text  # caveat verbatim
    frame = at.dataframe[-1].value
    assert "Oil_spot" in set(frame["Clase del modelo"])


def test_the_colour_card_shows_verdict_agreement_cause_and_key_metrics():
    analysis = fk.color_analysis("NO CONCLUYENTE", "NO VERIFICADO",
                                 cause="La imagen no contiene información de color.")
    text = page_text(make_app(step=1, auto={"surface_inference": fk.inference(
        fk.detection("Water_spot", analysis=analysis))}))

    assert "No concluyente" in text and "NO VERIFICADO" in text
    assert "Causa: La imagen no contiene información de color." in text
    assert "Fracción de óxido: 31.0 %" in text


def test_an_empty_surface_result_does_not_claim_a_clean_surface():
    text = page_text(make_app(step=1, auto={"surface_inference": fk.inference()}))

    assert "Sin detecciones no implica superficie limpia" in text
    assert "no tiene clase de óxido" in text


def test_detections_show_kpis_term_iso_reference_and_say_once_it_is_not_a_defect():
    auto = {"weld_inference": fk.inference(
        fk.detection("Crack", 0.91), fk.detection("Good Welding", 0.99), model="weld")}
    at = make_app(step=2, auto=auto)

    text = page_text(at)
    assert "Indicaciones totales" in text and "Confianza máxima" in text and "ONNX Runtime" in text
    assert text.count("No se evaluó ningún criterio de aceptación") == 1
    assert "defecto" not in text.lower().replace("defectología", "")
    frame = at.dataframe[0].value
    assert list(frame["Indicación"]) == ["Fisura", "Cordón localizado"]
    assert list(frame["Ref. ISO 6520-1"]) == ["100", "No aplica"]
    assert "91.0 %" in text  # the clean bead (99 %) is not an indication


def test_a_lone_good_welding_detection_is_a_localisation_not_an_approval():
    auto = {"weld_inference": fk.inference(fk.detection("Good Welding", 0.99), model="weld")}
    text = page_text(make_app(step=2, auto=auto))

    assert "Cordón localizado" in text
    assert "no es evidencia de aceptación" in text
    assert "Cordón sin indicaciones" not in text
    assert 'class="ndt-banner ok"' not in text  # never the green "all good" treatment


def test_no_detections_at_all_is_not_shown_as_approval_either():
    auto = {"weld_inference": fk.inference(model="weld")}
    text = page_text(make_app(step=2, auto=auto))

    assert 'class="ndt-banner ok"' not in text


def test_a_crack_next_to_a_located_bead_shows_no_localisation_banner():
    auto = {"weld_inference": fk.inference(
        fk.detection("Crack", 0.91), fk.detection("Good Welding", 0.99), model="weld")}
    text = page_text(make_app(step=2, auto=auto))

    assert 'class="ndt-banner ok"' not in text
    assert "Cordón localizado" not in text  # the row label lives in the table, not in a banner


# --- advisor ----------------------------------------------------------------------------


def calculate(at, material="astm_a36", thickness=10.0, load="dinamica"):
    at.selectbox(key="adv_material").select(material)
    at.selectbox(key="adv_load").select(load)
    at.number_input(key="adv_thickness").set_value(thickness)
    at.button(key="adv_calculate").click()
    return at.run()


def test_the_advisor_lives_in_step_one_with_unknown_temperature_by_default():
    at = make_app(step=1)

    assert at.checkbox(key="adv_temp_unknown").value is True
    assert at.number_input(key="adv_temp").disabled is True
    assert "Asistente pre-soldeo" in page_text(at)


def test_the_advisor_flow_calculate_show_apply_and_persist_across_steps():
    api = fk.FakeApi()
    at = make_app(api, step=1)
    at.text_input(key="fld_soldador").set_value("J. Pérez").run()
    at.number_input(key="fld_voltaje").set_value(24.5).run()
    at = calculate(at, "astm_a36", 10.0, "dinamica")

    sent = [c[1] for c in api.calls if c[0] == "recommend_preweld"][-1]
    assert sent == {"material": "astm_a36", "load": "dinamica", "thickness_mm": 10.0,
                    "base_metal_temp_c": None, "low_temperature_service": False,
                    "contaminant": None, "galvanized": False}
    text = page_text(at)
    assert "E7018" in text and "140 – 200 A" in text and "23.2 – 28 V" in text
    assert "Requiere WPS calificado" in text
    assert "orientativa y no sustituye un WPS calificado" in text  # disclaimer, not collapsed
    assert "edición de ~1996-2000" in text  # D1.1 caveat, not collapsed
    assert "sin dato verificado" in text  # null measure shows its reason
    assert "Crítico" in text and "Precaución" in text and "Información" in text
    assert "https://example.org/s1" in text

    # Apply: traceability fields only; measured values untouched.
    at.button(key="adv_apply").click().run()
    assert at.text_input(key="fld_material_base").value == "ASTM A36 / 10 mm"
    assert at.text_input(key="fld_consumible").value == "E7018"
    assert at.text_input(key="fld_proceso").value == "SMAW"
    assert at.number_input(key="fld_voltaje").value == 24.5  # not overwritten
    assert at.number_input(key="fld_amperaje").value == 0.0  # still "not recorded"
    assert at.text_input(key="fld_soldador").value == "J. Pérez"

    # Leave the step and come back: everything persists.
    at.sidebar.button(key="nav_2").click().run()
    at.sidebar.button(key="nav_1").click().run()
    assert not at.exception
    assert at.text_input(key="fld_material_base").value == "ASTM A36 / 10 mm"
    assert at.text_input(key="fld_proceso").value == "SMAW"
    assert at.selectbox(key="adv_material").value == "astm_a36"
    assert "E7018" in page_text(at)  # the recommendation is still shown (inputs unchanged)


def test_changing_an_input_hides_the_recommendation_and_blocks_apply():
    at = calculate(make_app(step=1))
    assert "adv_apply" in [b.key for b in at.button]

    at.number_input(key="adv_thickness").set_value(25.0).run()

    text = page_text(at)
    assert "Recomendación desactualizada" in text
    assert "140 – 200 A" not in text
    assert "adv_apply" not in [b.key for b in at.button]

    at.number_input(key="adv_thickness").set_value(10.0).run()  # back to the calculated inputs
    assert "140 – 200 A" in page_text(at)


def test_a_known_temperature_is_sent_and_zero_degrees_is_a_real_reading():
    api = fk.FakeApi()
    at = make_app(api, step=1)
    at.checkbox(key="adv_temp_unknown").uncheck().run()
    at.number_input(key="adv_temp").set_value(0.0).run()
    at = calculate(at)

    sent = [c[1] for c in api.calls if c[0] == "recommend_preweld"][-1]
    assert sent["base_metal_temp_c"] == 0.0


def test_null_electrical_values_show_the_reason_never_zero():
    at = calculate(make_app(step=1), "aisi_4140", 25.0, "estructural")

    text = page_text(at)
    assert "E10018-D2: sin dato verificado; usar la ficha del fabricante" in text
    assert "0 A" not in text and "0 V" not in text.replace("23.2", "")


def test_typical_values_are_marked_approximate():
    from ui import advisor_format

    assert advisor_format.format_measure(fk.measure(150.0, 150.0, typical=True)) == "aprox. 150 A"


def test_the_contaminant_is_prefilled_from_a_conclusive_colour_verdict_and_stays_editable():
    auto = {"surface_inference": fk.inference(fk.detection("Water_spot", analysis=fk.color_analysis(
        "OXIDO", "RECLASIFICADO")))}
    api = fk.FakeApi()
    at = make_app(api, step=1, auto=auto)

    assert at.selectbox(key="adv_contaminant").value == "OXIDO"
    assert "completado por el filtro colorimétrico" in page_text(at)

    at.selectbox(key="adv_contaminant").select("ACEITE").run()
    assert at.selectbox(key="adv_contaminant").value == "ACEITE"  # the operator edit wins
    calculate(at)
    assert [c[1] for c in api.calls if c[0] == "recommend_preweld"][-1]["contaminant"] == "ACEITE"


def test_an_inconclusive_colour_verdict_does_not_prefill():
    auto = {"surface_inference": fk.inference(fk.detection("Water_spot", analysis=fk.color_analysis(
        "NO CONCLUYENTE", "NO VERIFICADO")))}

    assert make_app(step=1, auto=auto).selectbox(key="adv_contaminant").value == "NINGUNO"


def test_an_advisor_validation_error_is_shown_not_raised():
    api = fk.FakeApi(advisor_error=ApiError(422, "Espesor fuera de rango (0-300 mm)"))
    at = calculate(make_app(api, step=1))

    assert not at.exception
    assert "Espesor fuera de rango (0-300 mm)" in page_text(at)


# --- electrical precaution in the evaluation step ---------------------------------------


def advisor_state():
    rec = fk.recommendation()
    inputs = {"material": "astm_a36", "load": "dinamica", "thickness_mm": 10.0,
              "base_metal_temp_c": None, "low_temperature_service": False,
              "contaminant": None, "galvanized": False}
    return {"result": rec, "inputs_used": inputs}


def test_a_recorded_current_outside_the_recommended_range_raises_a_precaution():
    text = page_text(make_app(step=3, measurements={"vgroove": fk.VGROOVE_OK},
                              manual={"amperaje": 260.0, "voltaje": 25.0}, advisor=advisor_state()))

    assert "Parámetro eléctrico fuera del rango recomendado" in text
    assert "260" in text and "140 – 200 A" in text


def test_no_precaution_when_unrecorded_or_inside_the_range():
    for manual in ({}, {"amperaje": 0.0, "voltaje": 0.0}, {"amperaje": 170.0, "voltaje": 25.0}):
        text = page_text(make_app(step=3, manual=manual, advisor=advisor_state()))
        assert "fuera del rango recomendado" not in text


def test_no_precaution_without_a_recommendation():
    text = page_text(make_app(step=3, manual={"amperaje": 999.0, "voltaje": 999.0}))

    assert "fuera del rango recomendado" not in text


# --- ISO 17637 record and viewing conditions (step 1) ------------------------------------------


def test_step_one_offers_the_optional_iso_17637_inputs_empty_by_default():
    at = make_app(step=1)

    assert any("Registro de ensayo visual" in e.label for e in at.expander)
    assert at.text_input(key="fld_fabricante_componente").value == ""
    assert at.text_input(key="fld_inspector_nombre").value == ""
    assert at.selectbox(key="fld_nivel_calidad").value == "No especificado"
    assert at.selectbox(key="fld_norma").value == "No especificada"
    for key in ("fld_iluminancia_lx", "fld_distancia_observacion_mm", "fld_angulo_observacion_deg", "fld_espesor_mm"):
        assert at.number_input(key=key).value is None, key
    assert not at.exception


def test_nothing_is_recorded_as_a_reading_until_the_operator_types_one():
    at = make_app(step=1)

    assert at.session_state["ficha"]["manual_data"]["iluminancia_lx"] is None
    assert "fuera de ISO 17637" not in page_text(at)


def test_low_illuminance_raises_a_precaution_and_never_blocks_the_flow():
    at = make_app(step=1)
    at.number_input(key="fld_iluminancia_lx").set_value(120.0).run()

    text = page_text(at)
    assert "Condiciones de observación fuera de ISO 17637" in text
    assert "120" in text
    assert at.button(key="next_2").disabled is False
    assert not at.exception


def test_far_viewing_distance_and_shallow_angle_each_raise_a_precaution():
    at = make_app(step=1)
    at.number_input(key="fld_distancia_observacion_mm").set_value(900.0).run()
    at.number_input(key="fld_angulo_observacion_deg").set_value(10.0).run()

    text = page_text(at)
    assert "Distancia de observación de 900 mm" in text
    assert "Ángulo de observación de 10°" in text


def test_compliant_viewing_conditions_raise_no_precaution():
    at = make_app(step=1)
    at.number_input(key="fld_iluminancia_lx").set_value(500.0).run()
    at.number_input(key="fld_distancia_observacion_mm").set_value(400.0).run()
    at.number_input(key="fld_angulo_observacion_deg").set_value(45.0).run()

    assert "fuera de ISO 17637" not in page_text(at)


def test_the_viewing_condition_precaution_is_repeated_in_the_evaluation_step():
    text = page_text(make_app(step=3, manual={"iluminancia_lx": 120.0}))

    assert "Condiciones de observación fuera de ISO 17637" in text


def test_the_iso_inputs_survive_leaving_and_coming_back_to_step_one():
    at = make_app(step=1)
    at.text_input(key="fld_inspector_nombre").set_value("A. Rojas").run()
    at.selectbox(key="fld_nivel_calidad").select("C").run()
    at.number_input(key="fld_espesor_mm").set_value(10.0).run()

    manual = at.session_state["ficha"]["manual_data"]
    assert manual["inspector_nombre"] == "A. Rojas"
    assert manual["nivel_calidad"] == "C"
    assert manual["espesor_mm"] == 10.0


# --- step 4 --------------------------------------------------------------------------------


def confirm(at):
    return at.button[[b.label for b in at.button].index("Confirmar dictamen")]


def test_the_report_links_the_pdf_and_records_the_dictamen():
    at = make_app(step=4, measurements={"vgroove": fk.VGROOVE_OK})

    assert "http://localhost:8000/fichas/J-1.pdf" in page_text(at)
    at.selectbox(key="dictamen_verdict").select("RECHAZADO").run()
    confirm(at).click().run()

    assert at.session_state["ficha"]["manual_data"]["veredicto_final"] == "RECHAZADO"
    assert "Dictamen confirmado: RECHAZADO" in page_text(at)


def build_button(at):
    return at.button(key="build_ficha")


def test_the_report_step_builds_the_pdf_from_the_session_and_offers_the_download():
    api = fk.FakeApi()
    at = make_app(
        api, step=4, measurements={"vgroove": fk.VGROOVE_OK},
        manual={"inspector_nombre": "A. Rojas", "iluminancia_lx": 120.0, "tipo_junta": "A tope"},
        auto={"weld_inference": fk.inference(fk.detection("Good Welding", 0.99), model="weld")},
    )

    assert build_button(at).label == "Generar ficha técnica (PDF)"
    build_button(at).click().run()

    sent = [c for c in api.calls if c[0] == "build_ficha"]
    assert len(sent) == 1
    _, joint_id, context = sent[0]
    assert joint_id == "J-1"
    assert context["inspection"]["inspector_name"] == "A. Rojas"
    assert context["inspection"]["joint_type"] == "A tope"
    assert context["capture_conditions"] == {"illuminance_lx": 120.0}
    assert [run["model"] for run in context["inferences"]] == ["weld"]
    assert at.get("download_button"), "the generated PDF must be offered for download"
    assert not at.exception


def test_a_pdf_failure_is_shown_verbatim_and_offers_no_download():
    api = fk.FakeApi(ficha_error=ApiError(503, "PDF rendering is unavailable: no Pango"))
    at = make_app(api, step=4, measurements={"vgroove": fk.VGROOVE_OK})
    build_button(at).click().run()

    assert any("PDF rendering is unavailable: no Pango" in e.value for e in at.error)
    assert not at.get("download_button")


def test_no_pdf_button_without_a_measured_joint():
    at = make_app(step=4)

    assert not [b for b in at.button if b.key == "build_ficha"]


def test_the_dictamen_has_no_preselected_value_and_cannot_be_confirmed_without_a_choice():
    at = make_app(step=4, measurements={"vgroove": fk.VGROOVE_OK})

    assert at.selectbox(key="dictamen_verdict").value is None
    assert confirm(at).disabled is True
    assert "veredicto_final" not in at.session_state["ficha"]["manual_data"]
    assert "Dictamen confirmado" not in page_text(at)


def test_approving_with_a_consistent_record_confirms_without_a_justification():
    at = make_app(step=4, measurements={"vgroove": fk.VGROOVE_OK})
    at.selectbox(key="dictamen_verdict").select("APROBADO").run()

    assert "Dictamen en conflicto con la evidencia" not in page_text(at)
    confirm(at).click().run()

    assert at.session_state["ficha"]["manual_data"]["veredicto_final"] == "APROBADO"


REJECTED_MODULE = {**fk.VGROOVE_OK, "verdict": "RECHAZADO", "fired_rules": ["included angle out of AWS D1.1 range (55-65°)"]}


@pytest.mark.parametrize("evidence", [REJECTED_MODULE, fk.VGROOVE_NO_MEDIBLE])
def test_approving_against_the_evidence_shows_a_critical_notice_and_demands_a_justification(evidence):
    at = make_app(step=4, measurements={"vgroove": evidence})
    at.selectbox(key="dictamen_verdict").select("APROBADO").run()

    text = page_text(at)
    assert "Dictamen en conflicto con la evidencia" in text
    assert evidence["verdict"] in text
    assert 'class="ndt-banner fail"' in text  # critical, not a soft hint

    confirm(at).click().run()  # no justification written

    assert "veredicto_final" not in at.session_state["ficha"]["manual_data"]
    assert "Dictamen confirmado" not in page_text(at)
    assert any("observaciones" in e.value.lower() for e in at.error)

    at.text_area(key="dictamen_observations").set_value(
        "Revisión visual: la junta cumple; el módulo falló por un reflejo."
    )
    confirm(at).click().run()

    manual = at.session_state["ficha"]["manual_data"]
    assert manual["veredicto_final"] == "APROBADO"
    assert "reflejo" in manual["observaciones"]
    assert "Dictamen confirmado: APROBADO" in page_text(at)


def test_rejecting_a_rejected_module_needs_no_justification_and_no_notice():
    at = make_app(step=4, measurements={"vgroove": REJECTED_MODULE})
    at.selectbox(key="dictamen_verdict").select("RECHAZADO").run()

    assert "Dictamen en conflicto con la evidencia" not in page_text(at)
    confirm(at).click().run()

    assert at.session_state["ficha"]["manual_data"]["veredicto_final"] == "RECHAZADO"


def test_a_confirmed_dictamen_is_kept_when_returning_to_the_step():
    at = make_app(step=4, manual={"veredicto_final": "RECHAZADO", "observaciones": "x"},
                  measurements={"vgroove": fk.VGROOVE_OK})

    assert at.selectbox(key="dictamen_verdict").value == "RECHAZADO"


def test_new_inspection_clears_the_dictamen_choice():
    at = make_app(step=4, measurements={"vgroove": fk.VGROOVE_OK})
    at.selectbox(key="dictamen_verdict").select("APROBADO").run()
    at.button(key="new_inspection").click().run()
    at.session_state["ficha"]["step"] = 4
    at.run()

    assert at.selectbox(key="dictamen_verdict").value is None


def test_rejected_rule_names_are_shown_in_spanish_with_their_threshold():
    evidence = {**fk.VGROOVE_OK, "verdict": "RECHAZADO",
                "fired_rules": ["global area rule (AWS D1.1, threshold=2.0%)", "regla desconocida (x=1)"]}
    text = page_text(make_app(step=3, measurements={"contaminant": evidence}))

    assert "Regla de área global (AWS D1.1, umbral 2.0 %)" in text
    assert "global area rule" not in text
    assert "regla desconocida (x=1)" in text  # unknown rules stay verbatim


def test_new_inspection_resets_the_ficha_and_the_advisor_widgets():
    at = calculate(make_app(step=1))
    at.sidebar.button(key="new_ficha").click().run()

    assert at.session_state["ficha"]["step"] == 1
    assert at.session_state["ficha"]["advisor"].get("result") is None
    assert at.text_input(key="fld_material_base").value == ""
