"""Report context of the ficha: ISO 17637 clause 7 map, conditions, provenance.

The builder is pure (no I/O, no Jinja). Everything an inspector might challenge in
the PDF is asserted here: which of the 13 minimum fields are recorded, what shows
"No registrado", that a weld localisation never reads as an acceptance, and that
out-of-standard viewing conditions are recorded but never block anything.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from api.schemas.ficha import FichaContext
from api.services import ficha_context as fcx
from api.storage.measurements import KIND_CONTAMINANT, PROVENANCE_AUTO, MeasurementRecord

pytestmark = pytest.mark.unit

JOINT_ID = "11111111-2222-4333-8444-555555555555"
NOT_RECORDED = "No registrado"


def view(context=None, *, measurements=(), overall="—"):
    return fcx.build_context_view(
        context if context is not None else FichaContext(),
        joint_id=JOINT_ID,
        measurements=list(measurements),
        overall_verdict=overall,
    )


def by_letter(result):
    return {row.letter: row for row in result.iso_rows}


def detection(name, confidence=0.8, bbox=(10, 10, 60, 40), analysis=None):
    item = {"class_id": 1, "class_name": name, "confidence": confidence, "bbox": list(bbox)}
    if analysis:
        item["color_analysis"] = analysis
    return item


def provenance(**overrides):
    base = {
        "model_name": "welding_model.onnx",
        "backend": "onnx",
        "model_sha256": "a" * 64,
        "confidence_threshold": 0.25,
        "iou_threshold": 0.7,
        "image_sha256": "b" * 64,
        "app_version": "0.1.0",
        "git_commit": "abc123def456",
        "colour_filter_status": None,
    }
    base.update(overrides)
    return base


def inference(model="weld", detections=(), prov=None, width=200, height=100):
    payload = {
        "model": model, "backend": "onnx", "image_width": width, "image_height": height,
        "detections": list(detections),
    }
    if prov is not None:
        payload["provenance"] = prov
    return payload


ANALYSIS = {
    "verdict": "OXIDO", "agreement": "RECLASIFICADO", "cause": None,
    "caveat": "Evidencia de color únicamente.", "pattern": None,
    "metrics": {"rust_fraction": 0.31, "valid_pixels": 900, "reference_available": True},
}

RECOMMENDATION = {
    "material_id": "astm_a36", "material_label": "ASTM A36", "load": "dinamica",
    "thickness_mm": 10.0, "base_metal_temp_c": None, "low_temperature_service": False,
    "contaminant": "OXIDO", "galvanized": False, "requires_qualified_wps": True,
    "primary": {
        "designation": "E7018", "process": "SMAW", "low_hydrogen": True,
        "rationale": "Unión simple: bajo hidrógeno.", "confidence": "secundario",
        "source_ids": ["s1"],
        "parameters": {
            "diameter_mm": {"unit": "mm", "minimum": 4.0, "maximum": 4.0, "typical": False,
                            "confidence": "secundario", "source_ids": [], "reason": None, "note": None},
            "amperage_a": {"unit": "A", "minimum": 140.0, "maximum": 200.0, "typical": False,
                           "confidence": "verificado", "source_ids": [], "reason": None, "note": None},
            "voltage_v": {"unit": "V", "minimum": None, "maximum": None, "typical": False,
                          "confidence": None, "source_ids": [],
                          "reason": "sin dato verificado; usar la ficha del fabricante", "note": None},
            "current": "AC / DC+", "transfer": None, "shielding_gas": None,
            "tabulated_thickness_mm": None, "notes": [],
        },
        "preheat": {
            "status": "requerido",
            "minimum_c": {"unit": "°C", "minimum": 66.0, "maximum": None, "typical": False,
                          "confidence": "verificado", "source_ids": [], "reason": None, "note": None},
            "interpass_max_c": {"unit": "°C", "minimum": None, "maximum": None, "typical": False,
                                "confidence": None, "source_ids": [], "reason": "sin dato", "note": None},
            "category": None, "band": None, "application_max_c": None,
            "application_max_minutes": None, "notes": [],
        },
    },
    "alternatives": [],
    "warnings": [
        {"code": "A", "severity": "info", "text": "Aviso informativo.", "confidence": "secundario", "source_ids": []},
        {"code": "B", "severity": "critico", "text": "Aviso crítico.", "confidence": "secundario", "source_ids": []},
    ],
    "process_advice": [],
    "disclaimer": "Esta recomendación es orientativa y no sustituye un WPS calificado.",
    "edition_caveat": "Valores de una edición antigua de AWS D1.1.",
    "sources": [{"id": "s1", "title": "Fuente", "url": "https://example.org/s1"}],
}


REJECTED = MeasurementRecord(
    id="aaaaaaaa-2222-4333-8444-555555555555",
    joint_id=JOINT_ID,
    kind=KIND_CONTAMINANT,
    provenance=PROVENANCE_AUTO,
    value={"global_area_pct": 5.4},
    verdict="RECHAZADO",
    fired_rules=["global area rule (AWS D1.1, threshold=2.0%)"],
    cause=None,
    created_at="2026-08-02T10:00:00+00:00",
)


# --- the wire model --------------------------------------------------------------------


def test_an_empty_context_is_valid_so_existing_clients_keep_working():
    context = FichaContext()

    assert context.inferences == [] and context.advisor is None
    assert context.capture_conditions.illuminance_lx is None


def test_blank_strings_count_as_not_entered():
    context = FichaContext.model_validate({"inspection": {"testing_body": "   ", "joint_type": ""}})

    assert context.inspection.testing_body is None
    assert context.inspection.joint_type is None


def test_negative_capture_values_are_rejected():
    with pytest.raises(ValidationError):
        FichaContext.model_validate({"capture_conditions": {"illuminance_lx": -5}})


def test_an_unbounded_inference_list_is_rejected():
    with pytest.raises(ValidationError):
        FichaContext.model_validate({"inferences": [inference()] * 5})


# --- ISO 17637 clause 7: the thirteen minimum fields ---------------------------------------


def test_the_thirteen_fields_of_clause_7_are_listed_in_order():
    rows = view().iso_rows

    assert [row.letter for row in rows] == list("abcdefghijklm")
    assert view().iso_total == 13


def test_an_empty_context_shows_not_registered_for_everything_except_the_joint_identity():
    result = view()
    rows = by_letter(result)

    assert JOINT_ID in rows["c"].value
    assert rows["c"].recorded is True
    for letter in "abdefghijkm":
        assert rows[letter].recorded is False, letter
        assert NOT_RECORDED in rows[letter].value, letter
    assert result.iso_recorded == 1


def test_the_result_row_is_not_recorded_until_the_inspector_decides_but_shows_the_module_verdict():
    row = by_letter(view(measurements=[REJECTED], overall="RECHAZADO"))["l"]

    assert row.recorded is False
    assert "RECHAZADO" in row.value
    assert NOT_RECORDED in row.value


def test_a_full_context_fills_every_field():
    context = FichaContext.model_validate(
        {
            "inspection": {
                "component_manufacturer": "Talleres Norte S.A.",
                "testing_body": "Laboratorio Andino",
                "component_id": "Spool 12",
                "joint_number": "J-07",
                "project_order": "OT-4411",
                "base_material": "ASTM A36 / 10 mm",
                "thickness_mm": 10,
                "joint_type": "A tope en V",
                "welding_process": "SMAW",
                "acceptance_standard": "ISO 5817",
                "quality_level": "C",
                "imperfection_location": "Pie del cordón, zona izquierda",
                "extent_of_testing": "Junta completa según plano P-12",
                "test_devices": "Cámara 12 MP, galga de soldadura",
                "inspector_name": "A. Rojas",
                "inspection_date": "2026-12-11",
                "inspector_verdict": "RECHAZADO",
                "inspector_observations": "Porosidad superficial visible.",
            },
            "inferences": [inference(detections=[detection("Porosity", 0.7)], prov=provenance())],
        }
    )

    result = view(context, measurements=[REJECTED], overall="RECHAZADO")
    rows = by_letter(result)

    assert result.iso_recorded == 13
    assert rows["a"].value == "Talleres Norte S.A."
    assert rows["b"].value == "Laboratorio Andino"
    assert "Spool 12" in rows["c"].value and "J-07" in rows["c"].value and "OT-4411" in rows["c"].value
    assert rows["d"].value == "ASTM A36 / 10 mm"
    assert rows["e"].value == "A tope en V"
    assert rows["f"].value == "10 mm"
    assert rows["g"].value == "SMAW"
    assert "ISO 5817" in rows["h"].value and "nivel C" in rows["h"].value
    assert "Pie del cordón" in rows["i"].value
    assert "global area rule" in rows["i"].value  # a fired module rule is an exceedance
    assert rows["j"].value == "Junta completa según plano P-12"
    assert "Cámara 12 MP" in rows["k"].value and "welding_model.onnx" in rows["k"].value
    assert "RECHAZADO" in rows["l"].value and "Porosidad superficial visible." in rows["l"].value
    assert "A. Rojas" in rows["m"].value and "2026-12-11" in rows["m"].value


def test_the_acceptance_criterion_row_says_the_modules_use_aws_thresholds():
    context = FichaContext.model_validate(
        {"inspection": {"acceptance_standard": "ISO 5817", "quality_level": "B"}}
    )

    text = by_letter(view(context))["h"].value

    assert "AWS D1.1" in text
    assert "no se evalúa" in text.lower()


def test_a_standard_without_a_quality_level_says_so():
    context = FichaContext.model_validate({"inspection": {"acceptance_standard": "ISO 5817"}})

    assert "nivel de calidad no registrado" in by_letter(view(context))["h"].value


def test_unspecified_placeholders_from_the_ui_are_not_recorded_as_a_choice():
    context = FichaContext.model_validate(
        {"inspection": {"acceptance_standard": "No especificada", "quality_level": "No especificado"}}
    )

    row = by_letter(view(context))["h"]

    assert row.recorded is False
    assert "ISO 5817" not in row.value.split("AWS")[0]


def test_name_without_date_is_recorded_partially_and_flags_the_gap():
    context = FichaContext.model_validate({"inspection": {"inspector_name": "A. Rojas"}})

    row = by_letter(view(context))["m"]

    assert "A. Rojas" in row.value and NOT_RECORDED in row.value
    assert row.recorded is False


def test_the_model_indications_are_listed_with_their_location_in_the_imperfections_row():
    context = FichaContext.model_validate(
        {"inferences": [inference(detections=[detection("Crack", 0.9, (10, 10, 50, 30))])]}
    )

    row = by_letter(view(context))["i"]

    assert "Crack" in row.value
    assert "Superior izquierda" in row.value
    assert "no evaluada" in row.value.lower()


# --- capture conditions (clause 4) ----------------------------------------------------------


def test_capture_conditions_not_entered_are_not_registered_and_raise_no_notice():
    result = view()

    assert [line.value for line in result.capture_lines] == [NOT_RECORDED] * 3
    assert result.capture_notice is None


def test_capture_conditions_inside_the_limits_have_no_notice():
    context = FichaContext.model_validate(
        {"capture_conditions": {"illuminance_lx": 500, "viewing_distance_mm": 400, "viewing_angle_deg": 45}}
    )

    result = view(context)

    assert result.capture_notice is None
    assert result.capture_lines[0].value == "500 lx"
    assert result.capture_lines[1].value == "400 mm"
    assert result.capture_lines[2].value == "45°"


def test_capture_conditions_outside_the_limits_are_recorded_and_never_block():
    context = FichaContext.model_validate(
        {"capture_conditions": {"illuminance_lx": 120, "viewing_distance_mm": 800, "viewing_angle_deg": 20}}
    )

    result = view(context)

    assert result.capture_notice.startswith("Condiciones de observación fuera de ISO 17637")
    assert "120" in result.capture_notice and "800" in result.capture_notice and "20" in result.capture_notice
    assert result.iso_total == 13  # the rest of the report is unaffected


def test_a_partial_entry_is_judged_only_on_what_was_entered():
    context = FichaContext.model_validate({"capture_conditions": {"illuminance_lx": 200}})

    result = view(context)

    assert "200" in result.capture_notice
    assert [line.value for line in result.capture_lines[1:]] == [NOT_RECORDED] * 2


# --- model indications: a located weld bead is not an acceptance ------------------------------


def test_good_welding_is_listed_as_a_weld_localisation_never_as_acceptance():
    context = FichaContext.model_validate(
        {"inferences": [inference(detections=[detection("Good Welding", 0.99), detection("Crack", 0.4)])]}
    )

    [group] = view(context).indication_groups
    classes = {row.model_class: row for row in group.rows}

    assert classes["Good Welding"].term == "Cordón localizado"
    assert classes["Good Welding"].is_localisation is True
    assert classes["Crack"].is_localisation is False
    rendered = " ".join(
        [classes["Good Welding"].term, classes["Good Welding"].detail, group.note]
    ).lower()
    for claim in ("aprob", "sin indicaciones", "correcto", "aceptable"):
        assert claim not in rendered, claim
    assert "no es evidencia de aceptación" in group.note.lower()


def test_only_a_localisation_means_no_indications_were_returned_not_that_the_weld_passed():
    context = FichaContext.model_validate(
        {"inferences": [inference(detections=[detection("Good Welding", 0.99)])]}
    )

    [group] = view(context).indication_groups

    assert group.indications == 0
    assert group.localised is True
    assert "no es evidencia de aceptación" in group.note.lower()


def test_an_inference_without_detections_still_gets_a_group_with_zero_indications():
    context = FichaContext.model_validate({"inferences": [inference()]})

    [group] = view(context).indication_groups

    assert group.rows == [] and group.indications == 0 and group.localised is False


def test_the_zone_label_uses_a_three_by_three_grid():
    assert fcx.zone_label((0, 0, 20, 20), 300, 300) == "Superior izquierda"
    assert fcx.zone_label((140, 140, 160, 160), 300, 300) == "Centro"
    assert fcx.zone_label((280, 280, 299, 299), 300, 300) == "Inferior derecha"
    assert fcx.zone_label((140, 0, 160, 20), 300, 300) == "Superior centro"
    assert fcx.zone_label((1, 1, 2, 2), 0, 0) == "Centro"


# --- colour verdicts ----------------------------------------------------------------------------


def test_stain_colour_verdicts_are_listed_and_labelled_as_uncalibrated():
    context = FichaContext.model_validate(
        {"inferences": [inference("surface", [detection("Water_spot", 0.5, analysis=ANALYSIS)])]}
    )

    result = view(context)

    [row] = result.color_rows
    assert row.model_class == "Water_spot"
    assert row.verdict == "Óxido"
    assert row.agreement == "RECLASIFICADO"
    assert row.caveat == "Evidencia de color únicamente."
    assert "sin calibrar con fotos reales" in result.color_note


def test_no_colour_section_data_without_stain_detections():
    context = FichaContext.model_validate({"inferences": [inference("surface", [detection("Crease")])]})

    assert view(context).color_rows == []


# --- provenance ------------------------------------------------------------------------------------


def test_each_inference_gets_a_provenance_group_with_hashes_and_thresholds():
    context = FichaContext.model_validate(
        {"inferences": [inference(detections=[detection("Crack")], prov=provenance())]}
    )

    [group] = view(context).provenance_groups
    lines = dict((line.label, line.value) for line in group.lines)

    assert lines["Modelo"] == "welding_model.onnx"
    assert lines["Motor de inferencia"] == "onnx"
    assert lines["SHA-256 del modelo"] == "a" * 64
    assert lines["Umbral de confianza"] == "0.25"
    assert lines["Umbral IoU (NMS)"] == "0.7"
    assert lines["SHA-256 de la imagen"] == "b" * 64
    assert lines["Versión de la aplicación"] == "0.1.0"
    assert lines["Commit"] == "abc123def456"


def test_the_commit_line_is_omitted_when_unknown():
    context = FichaContext.model_validate(
        {"inferences": [inference(prov=provenance(git_commit=None))]}
    )

    [group] = view(context).provenance_groups

    assert "Commit" not in [line.label for line in group.lines]


def test_the_colour_filter_status_is_printed_for_surface_runs():
    context = FichaContext.model_validate(
        {"inferences": [inference("surface", prov=provenance(
            model_name="surface_model.onnx", colour_filter_status="sin calibrar con fotos reales"))]}
    )

    [group] = view(context).provenance_groups
    lines = dict((line.label, line.value) for line in group.lines)

    assert lines["Filtro de color"] == "sin calibrar con fotos reales"


def test_an_inference_without_provenance_prints_not_registered_instead_of_inventing_it():
    context = FichaContext.model_validate({"inferences": [inference()]})

    [group] = view(context).provenance_groups
    lines = dict((line.label, line.value) for line in group.lines)

    assert lines["Modelo"] == NOT_RECORDED
    assert lines["SHA-256 del modelo"] == NOT_RECORDED
    assert lines["SHA-256 de la imagen"] == NOT_RECORDED


def test_no_provenance_group_without_any_inference():
    assert view().provenance_groups == []


def test_the_group_titles_name_the_model():
    context = FichaContext.model_validate({"inferences": [inference("weld"), inference("surface")]})

    titles = [group.title for group in view(context).provenance_groups]

    assert titles == ["Modelo del cordón", "Modelo de superficie"]


# --- advisor ----------------------------------------------------------------------------------------------


def test_the_advisor_result_is_summarised_for_the_ficha():
    context = FichaContext.model_validate({"advisor": RECOMMENDATION})

    advisor = view(context).advisor
    lines = dict((line.label, line.value) for line in advisor.lines)

    assert lines["Material base"] == "ASTM A36"
    assert lines["Espesor de la pieza más gruesa"] == "10 mm"
    assert lines["Contaminante declarado"] == "Óxido"
    assert lines["Consumible principal"] == "E7018 (SMAW)"
    assert lines["Corriente"] == "140 – 200 A"
    assert lines["Tensión"] == "sin dato verificado; usar la ficha del fabricante"
    assert lines["Precalentamiento"] == "Requerido · ≥ 66 °C"
    assert advisor.requires_qualified_wps is True
    assert advisor.disclaimer.startswith("Esta recomendación es orientativa")
    assert advisor.edition_caveat.startswith("Valores de una edición")


def test_advisor_warnings_are_listed_most_severe_first():
    advisor = view(FichaContext.model_validate({"advisor": RECOMMENDATION})).advisor

    assert [(w.severity, w.text) for w in advisor.warnings] == [
        ("Crítico", "Aviso crítico."),
        ("Información", "Aviso informativo."),
    ]


def test_no_advisor_section_without_a_result():
    assert view().advisor is None


# --- limitations ------------------------------------------------------------------------------------------


def test_the_limitations_note_says_photos_do_not_replace_direct_inspection():
    text = view().limitations.lower()

    assert "fotograf" in text
    assert "inspección visual directa" in text
    assert "no sustituye" in text
