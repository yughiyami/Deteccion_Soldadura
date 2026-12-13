"""Ficha payload assembly + HTML render (Slice 4b, tasks 4b.1/4b.2/4b.5).

Spec: `welding-inspection` — "Technical Report Generation"; `inspection-api` —
"Ficha Generation Endpoint".

WHY THE HTML STEP IS TESTED SEPARATELY FROM THE PDF STEP
--------------------------------------------------------
WeasyPrint needs native Pango/Cairo/GDK-Pixbuf libraries that are not installed
on a bare Windows host. If the only ficha test went through `write_pdf`, a
template bug and a missing `libpango` would look identical — and on the dev host
the whole thing would simply skip. So everything that is OUR logic (section
assembly, thresholds, rule attribution, NO MEDIBLE cause, provenance badges,
AWS references, autoescaping) is asserted here, on pure Jinja output, with no
native dependency at all. `tests/integration/test_api_fichas.py` owns the PDF
bytes and runs in the Linux `api` container.
"""

from __future__ import annotations

import pytest

from api.services import ficha_service
from api.storage.measurements import (
    KIND_CONTAMINANT,
    KIND_VGROOVE,
    PROVENANCE_AUTO,
    PROVENANCE_MANUAL,
    MeasurementRecord,
)

pytestmark = pytest.mark.unit

JOINT_ID = "11111111-2222-4333-8444-555555555555"


def _measurement(
    measurement_id: str,
    kind: str,
    *,
    verdict: str,
    value: dict,
    fired_rules=(),
    cause=None,
    provenance: str = PROVENANCE_AUTO,
    created_at: str = "2026-08-02T10:00:00+00:00",
) -> MeasurementRecord:
    return MeasurementRecord(
        id=measurement_id,
        joint_id=JOINT_ID,
        kind=kind,
        provenance=provenance,
        value=value,
        verdict=verdict,
        fired_rules=list(fired_rules),
        cause=cause,
        created_at=created_at,
    )


REJECTED_CONTAMINANT = _measurement(
    "aaaaaaaa-2222-4333-8444-555555555555",
    KIND_CONTAMINANT,
    verdict="RECHAZADO",
    value={"global_area_pct": 5.44, "critical_area_pct": 1.20},
    fired_rules=[
        "global area rule (AWS D1.1, threshold=2.0%)",
        "critical sub-zone rule (threshold=0.5%)",
    ],
)

UNMEASURABLE_VGROOVE = _measurement(
    "bbbbbbbb-2222-4333-8444-555555555555",
    KIND_VGROOVE,
    verdict="NO MEDIBLE",
    value={"angle_deg": None, "root_gap_mm": None, "K_px_mm": None},
    cause="bevel vertex not visible",
    created_at="2026-08-02T10:05:00+00:00",
)

MANUAL_VGROOVE = _measurement(
    "cccccccc-2222-4333-8444-555555555555",
    KIND_VGROOVE,
    verdict="APROBADO",
    value={"angle_deg": 60.0, "root_gap_mm": 2.5},
    provenance=PROVENANCE_MANUAL,
    created_at="2026-08-02T10:20:00+00:00",
)

ALL_MEASUREMENTS = [REJECTED_CONTAMINANT, UNMEASURABLE_VGROOVE, MANUAL_VGROOVE]


@pytest.fixture
def ficha():
    return ficha_service.build_ficha(ALL_MEASUREMENTS, joint_id=JOINT_ID)


@pytest.fixture
def html(ficha):
    return ficha_service.render_html(ficha)


# --- task 4b.1: the four sections exist, always ---------------------------


def test_the_four_ficha_sections_are_rendered(html):
    for title in ("Trazabilidad", "Geometr", "Defectolog", "Dimensionalidad"):
        assert title in html, f"missing section {title!r}"


def test_the_sections_are_present_even_with_no_data_for_them():
    """A joint inspected for cleanliness only still gets a complete ficha."""
    only_contaminant = ficha_service.build_ficha(
        [REJECTED_CONTAMINANT], joint_id=JOINT_ID
    )

    titles = [section.title for section in only_contaminant.sections]

    assert len(titles) == 4
    assert "Dimensionalidad" in titles


def test_the_joint_id_appears_in_trazabilidad(html):
    assert JOINT_ID in html


# --- task 4b.2: measured values vs AWS D1.1 thresholds --------------------


def test_measured_values_are_rendered(html):
    assert "5.44" in html  # global contaminated area, %
    assert "60" in html  # included angle, degrees
    assert "2.5" in html  # root gap, mm


def test_thresholds_are_rendered_next_to_the_measured_values(html):
    assert "2.0" in html  # global area threshold, %
    assert "0.5" in html  # critical sub-zone threshold, %
    assert "55" in html and "65" in html  # included angle range
    assert "2.0" in html and "3.0" in html  # root gap range


def test_every_row_carries_a_threshold_string(ficha):
    for section in ficha.sections:
        for row in section.rows:
            assert row.threshold, f"{section.title}/{row.label} has no threshold"


# --- task 4b.2: fired-rule attribution ------------------------------------


def test_fired_rules_are_attributed_verbatim(html):
    assert "global area rule (AWS D1.1, threshold=2.0%)" in html
    assert "critical sub-zone rule (threshold=0.5%)" in html


def test_a_rejected_verdict_without_its_rule_is_impossible(ficha):
    rejected = [
        row
        for section in ficha.sections
        for row in section.rows
        if row.verdict == "RECHAZADO"
    ]

    assert rejected
    for row in rejected:
        assert row.fired_rules, f"{row.label} is RECHAZADO with no rule attribution"


# --- task 4b.2: NO MEDIBLE cause / diagnosis ------------------------------


def test_the_no_medible_cause_is_rendered_for_the_audit_trail(html):
    assert "bevel vertex not visible" in html


def test_no_medible_is_never_conflated_with_rechazado(html):
    assert "NO MEDIBLE" in html
    assert "RECHAZADO" in html


# --- task 4b.2: provenance badges -----------------------------------------


def test_both_provenances_are_badged(html):
    assert "auto" in html
    assert "manual" in html


def test_every_row_keeps_the_provenance_of_its_measurement(ficha):
    provenances = {
        row.provenance for section in ficha.sections for row in section.rows
    }

    assert provenances == {PROVENANCE_AUTO, PROVENANCE_MANUAL}


# --- task 4b.2: AWS D1.1 references ---------------------------------------


def test_aws_references_are_rendered(html):
    assert "AWS D1.1" in html


def test_every_acceptance_row_cites_a_reference(ficha):
    acceptance_rows = [
        row
        for section in ficha.sections
        if section.title != "Trazabilidad"
        for row in section.rows
    ]

    assert acceptance_rows
    for row in acceptance_rows:
        assert "AWS D1.1" in row.reference, row.label


# --- task 4b.2: annotated images ------------------------------------------


def test_annotated_images_are_embedded_when_they_exist():
    with_images = ficha_service.build_ficha(
        ALL_MEASUREMENTS, joint_id=JOINT_ID, images=["contaminant.png"]
    )

    html = ficha_service.render_html(with_images)

    assert 'src="contaminant.png"' in html


def test_a_joint_with_no_annotated_images_still_renders(html):
    """Nothing writes `data/artifacts/<joint_id>/` yet — see the 4b report."""
    assert "<img" not in html
    assert "sin im" in html.lower() or "no annotated" in html.lower()


def test_only_known_image_suffixes_are_ever_embedded():
    hostile = ficha_service.build_ficha(
        ALL_MEASUREMENTS,
        joint_id=JOINT_ID,
        images=["ok.png", "payload.svg", "../../etc/passwd"],
    )

    assert [image.filename for image in hostile.images] == ["ok.png"]


# --- the injection surface Judgment Day flagged ---------------------------


def test_free_text_from_a_module_is_escaped_not_interpolated():
    """`cause` and `fired_rules` are free text. Autoescaping stays ON."""
    hostile = _measurement(
        "dddddddd-2222-4333-8444-555555555555",
        KIND_VGROOVE,
        verdict="NO MEDIBLE",
        value={},
        cause='<script>alert("xss")</script>',
        fired_rules=['<img src=x onerror="alert(1)">'],
    )

    html = ficha_service.render_html(ficha_service.build_ficha([hostile], joint_id=JOINT_ID))

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert 'onerror="alert(1)"' not in html


def test_the_jinja_environment_has_autoescaping_enabled():
    assert ficha_service.template_environment().autoescape is True


# --- payload persisted alongside the PDF ----------------------------------


def test_the_payload_round_trips_as_json(ficha):
    import json

    payload = ficha.to_payload()

    assert json.loads(json.dumps(payload))["joint_id"] == JOINT_ID
    assert len(payload["sections"]) == 4
    assert payload["overall_verdict"] == "RECHAZADO"


def test_the_overall_verdict_is_the_worst_of_the_measurements():
    approved_only = ficha_service.build_ficha([MANUAL_VGROOVE], joint_id=JOINT_ID)
    unmeasurable = ficha_service.build_ficha(
        [MANUAL_VGROOVE, UNMEASURABLE_VGROOVE], joint_id=JOINT_ID
    )

    assert approved_only.overall_verdict == "APROBADO"
    assert unmeasurable.overall_verdict == "NO MEDIBLE"


# --- report context: ISO 17637, conditions, provenance, advisor ---------------------


def _context(**overrides):
    from api.schemas.ficha import FichaContext

    return FichaContext.model_validate(overrides)


def _render(context=None, measurements=ALL_MEASUREMENTS):
    built = ficha_service.build_ficha(measurements, joint_id=JOINT_ID, context=context)
    return ficha_service.render_html(built)


def _inference(model="weld", detections=(), provenance=None):
    payload = {
        "model": model, "backend": "onnx", "image_width": 200, "image_height": 100,
        "detections": list(detections),
    }
    if provenance:
        payload["provenance"] = provenance
    return payload


def _detection(name, confidence=0.9, analysis=None):
    item = {"class_id": 1, "class_name": name, "confidence": confidence, "bbox": [10, 10, 60, 40]}
    if analysis:
        item["color_analysis"] = analysis
    return item


def test_the_iso_17637_block_is_always_rendered_even_without_a_context():
    html = _render(measurements=[])

    assert "ISO 17637, apartado 7" in html
    assert html.count("No registrado") >= 10  # twelve of the thirteen fields are empty
    assert "Campos registrados: 1 de 13" in html


def test_a_filled_context_renders_the_values_it_was_given():
    html = _render(_context(inspection={
        "component_manufacturer": "Talleres Norte S.A.",
        "inspector_name": "A. Rojas",
        "inspection_date": "2026-12-11",
    }))

    assert "Talleres Norte S.A." in html
    assert "A. Rojas" in html and "2026-12-11" in html


def test_out_of_standard_viewing_conditions_are_recorded_in_the_pdf():
    html = _render(_context(capture_conditions={"illuminance_lx": 120}))

    assert "Condiciones de observación fuera de ISO 17637" in html
    assert "120" in html


def test_compliant_or_absent_viewing_conditions_print_no_notice():
    assert "fuera de ISO 17637" not in _render()
    assert "fuera de ISO 17637" not in _render(_context(capture_conditions={"illuminance_lx": 500}))


def test_a_weld_localisation_is_never_rendered_as_an_approval():
    html = _render(
        _context(inferences=[_inference(detections=[_detection("Good Welding", 0.99)])]),
        measurements=[REJECTED_CONTAMINANT],
    )

    assert "Cordón localizado" in html
    assert "no es evidencia de aceptación" in html
    # The only verdicts in the document are the ones of the measurements (the CSS
    # class names mention APROBADO, so look at the rendered elements).
    assert ">APROBADO<" not in html
    assert "Cordón sin indicaciones" not in html


def test_stain_colour_verdicts_and_the_uncalibrated_label_reach_the_pdf():
    analysis = {"verdict": "OXIDO", "agreement": "RECLASIFICADO", "cause": None,
                "caveat": "Evidencia de color únicamente.", "pattern": None,
                "metrics": {"rust_fraction": 0.31, "valid_pixels": 900, "reference_available": True}}
    html = _render(_context(inferences=[_inference("surface", [_detection("Water_spot", 0.5, analysis)])]))

    assert "Veredictos del filtro de color" in html
    assert "Óxido" in html and "RECLASIFICADO" in html
    assert "sin calibrar con fotos reales" in html


def test_the_advisor_result_reaches_the_pdf_with_its_disclaimer():
    from tests.unit.test_ficha_context import RECOMMENDATION

    html = _render(_context(advisor=RECOMMENDATION))

    assert "Asistente pre-soldeo" in html
    assert "E7018 (SMAW)" in html
    assert "140 – 200 A" in html
    assert "no sustituye un WPS calificado" in html
    assert "Requiere WPS calificado" in html


def test_provenance_prints_the_hashes_and_thresholds():
    from tests.unit.test_ficha_context import provenance

    html = _render(_context(inferences=[_inference(provenance=provenance())]))

    assert "Procedencia de la inferencia" in html
    assert "a" * 64 in html and "b" * 64 in html
    assert "welding_model.onnx" in html
    assert "0.25" in html


def test_sections_for_absent_data_are_omitted_instead_of_printed_empty():
    html = _render()

    assert "Veredictos del filtro de color" not in html
    assert "Procedencia de la inferencia" not in html
    assert "Asistente pre-soldeo" not in html


def test_free_text_of_the_context_is_escaped_not_interpolated():
    html = _render(_context(
        inspection={"inspector_observations": '<script>alert("x")</script>', "test_devices": '<img src=x onerror="alert(1)">'},
        advisor=None,
    ))

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert 'onerror="alert(1)"' not in html


def test_the_limitations_note_is_in_every_ficha():
    assert "no sustituye la inspección visual directa" in _render()


def test_the_payload_keeps_the_iso_record_and_provenance_as_json():
    import json

    built = ficha_service.build_ficha(
        ALL_MEASUREMENTS, joint_id=JOINT_ID,
        context=_context(capture_conditions={"illuminance_lx": 100}),
    )

    payload = json.loads(json.dumps(built.to_payload()))

    assert len(payload["context"]["iso17637"]) == 13
    assert payload["context"]["capture_notice"].startswith("Condiciones de observación fuera de ISO 17637")


def _subtitle(html: str) -> str:
    return html.split("</p>")[0]


def test_the_header_labels_the_module_verdict_and_shows_the_inspectors_dictamen_apart():
    html = _render(
        _context(inspection={"inspector_verdict": "RECHAZADO"}), measurements=[MANUAL_VGROOVE]
    )

    header = _subtitle(html)
    assert "Veredicto de los módulos" in header
    assert 'verdict-APROBADO">APROBADO<' in header
    assert "Dictamen del inspector" in header
    assert 'verdict-RECHAZADO">RECHAZADO<' in header


def test_the_header_has_no_dictamen_until_the_inspector_confirms_one():
    header = _subtitle(_render(measurements=[MANUAL_VGROOVE]))

    assert "Veredicto de los módulos" in header
    assert "Dictamen del inspector" not in header


def test_headings_never_sit_alone_at_the_foot_of_a_page():
    html = _render()

    assert "break-after: avoid" in html


def test_tables_never_grow_past_the_page_margin():
    # A long unbroken value (an ISO timestamp in Trazabilidad) widened the
    # table past the right margin in WeasyPrint and cut the last column off.
    html = _render()

    assert "overflow-wrap: anywhere" in html
    assert "white-space: nowrap" not in html
