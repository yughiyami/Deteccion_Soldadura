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
