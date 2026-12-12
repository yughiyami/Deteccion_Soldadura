"""`GET /fichas/{joint_id}.pdf` end to end (Slice 4b, tasks 4b.3/4b.5).

Spec: `inspection-api` — "Ficha Generation Endpoint"; `welding-inspection` —
"Technical Report Generation".

EXECUTION ENVIRONMENT (design.md, "Testing Strategy")
-----------------------------------------------------
The PDF assertions need WeasyPrint's native Pango/Cairo/GDK-Pixbuf libraries.
The canonical run of this file is INSIDE the Linux `api` container
(`docker compose run --rm api pytest tests/integration/test_api_fichas.py`).
On a bare Windows host those libraries are absent, so the PDF tests skip — and
the pure template logic is still covered, unconditionally, by
`tests/unit/test_ficha_template.py`. Skipping here therefore never hides a
template bug; it only hides a missing `libpango`.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from api.storage import fichas as fichas_store
from api.storage import measurements as measurements_store
from api.storage.ids import new_id
from modules.contaminant.result import ContaminantResult
from modules.vgroove.result import CAUSE_BEVEL_VERTEX_NOT_VISIBLE, VGrooveResult

pytestmark = pytest.mark.integration


def _has_weasyprint() -> bool:
    try:
        import weasyprint  # noqa: F401
    except Exception:  # pragma: no cover - host without the native libs
        return False
    return True


requires_weasyprint = pytest.mark.skipif(
    not _has_weasyprint(),
    reason="WeasyPrint native libs (Pango/Cairo/GDK) — run inside the api container",
)


@pytest.fixture
def joint_with_measurements(api_db):
    """A joint carrying one RECHAZADO auto row and one NO MEDIBLE row."""
    joint_id = new_id()

    measurements_store.record_measurement(
        api_db,
        joint_id=joint_id,
        result=ContaminantResult(
            verdict="RECHAZADO",
            cause=None,
            fired_rules=["global area rule (AWS D1.1, threshold=2.0%)"],
            global_area_pct=5.44,
            critical_area_pct=0.10,
        ),
    )
    measurements_store.record_measurement(
        api_db,
        joint_id=joint_id,
        result=VGrooveResult(
            verdict="NO MEDIBLE",
            cause=CAUSE_BEVEL_VERTEX_NOT_VISIBLE,
            fired_rules=[],
            angle_deg=None,
            root_gap_mm=None,
            K_px_mm=None,
        ),
    )
    return joint_id


# --- the contract Slice 3a already fixed (must survive 4b) ----------------


def test_an_unknown_joint_is_a_404(client):
    response = client.get(f"/fichas/{new_id()}.pdf")

    assert response.status_code == 404
    assert "no inspection data" in response.json()["detail"]


def test_a_malformed_joint_id_never_reaches_the_filesystem(client):
    response = client.get("/fichas/..%2F..%2Fetc%2Fpasswd.pdf")

    assert response.status_code in (404, 422)
    assert "passwd" not in response.text


def test_the_endpoint_no_longer_returns_501(client, joint_with_measurements):
    response = client.get(f"/fichas/{joint_with_measurements}.pdf")

    assert response.status_code != 501


# --- task 4b.5: real PDF bytes --------------------------------------------


@requires_weasyprint
def test_the_response_is_a_non_empty_pdf(client, joint_with_measurements):
    response = client.get(f"/fichas/{joint_with_measurements}.pdf")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.content, "empty PDF body"
    assert response.content.startswith(b"%PDF-"), response.content[:16]
    assert response.content.rstrip().endswith(b"%%EOF")


@requires_weasyprint
def test_the_pdf_is_persisted_to_the_fichas_table(
    client, api_db, settings, joint_with_measurements
):
    response = client.get(f"/fichas/{joint_with_measurements}.pdf")
    assert response.status_code == 200

    record = fichas_store.get_ficha(api_db, joint_with_measurements)

    assert record is not None
    assert record.pdf_path, "pdf_path not persisted"

    on_disk = settings.artifacts_dir / joint_with_measurements / "ficha.pdf"
    assert on_disk.exists()
    assert on_disk.read_bytes() == response.content

    payload = json.loads(record.payload_json)
    assert payload["joint_id"] == joint_with_measurements
    assert len(payload["sections"]) == 4


@requires_weasyprint
def test_regenerating_a_ficha_updates_the_single_row(
    client, api_db, joint_with_measurements
):
    """`fichas.joint_id` is the primary key — a second request upserts."""
    client.get(f"/fichas/{joint_with_measurements}.pdf")
    client.get(f"/fichas/{joint_with_measurements}.pdf")

    rows = api_db.connection().execute(
        "SELECT COUNT(*) AS n FROM fichas WHERE joint_id = ?",
        (joint_with_measurements,),
    ).fetchone()

    assert rows["n"] == 1


# --- task 4b.5: the strings that MUST reach the document ------------------


@requires_weasyprint
def test_the_rendered_html_carries_provenance_rules_and_cause(
    api_db, joint_with_measurements
):
    """Asserted on the HTML, before PDF conversion, per task 4b.5."""
    from api.services import ficha_service

    records = measurements_store.list_measurements(api_db, joint_with_measurements)
    html = ficha_service.render_html(
        ficha_service.build_ficha(records, joint_id=joint_with_measurements)
    )

    assert "auto" in html
    assert "global area rule (AWS D1.1, threshold=2.0%)" in html
    assert CAUSE_BEVEL_VERTEX_NOT_VISIBLE in html
    assert "5.44" in html


@requires_weasyprint
def test_a_manual_measurement_is_badged_manual_in_the_ficha(
    api_db, joint_with_measurements
):
    from api.services import ficha_service

    measurements_store.record_manual_measurement(
        api_db,
        joint_id=joint_with_measurements,
        kind=measurements_store.KIND_VGROOVE,
        verdict="APROBADO",
        fired_rules=[],
        value={"angle_deg": 60.0, "root_gap_mm": 2.5},
    )

    records = measurements_store.list_measurements(api_db, joint_with_measurements)
    ficha = ficha_service.build_ficha(records, joint_id=joint_with_measurements)

    provenances = {row.provenance for s in ficha.sections for row in s.rows}
    assert provenances == {"auto", "manual"}


@requires_weasyprint
def test_an_annotated_image_on_disk_is_embedded_in_the_pdf(
    client, settings, joint_with_measurements
):
    """Nothing WRITES these yet (see the 4b report); the renderer reads them."""
    import cv2

    artifact_dir = settings.artifacts_dir / joint_with_measurements
    artifact_dir.mkdir(parents=True, exist_ok=True)
    image = np.full((40, 60, 3), 200, dtype=np.uint8)
    cv2.imwrite(str(artifact_dir / "contaminant.png"), image)

    without_image = client.get(f"/fichas/{joint_with_measurements}.pdf")

    artifact_dir = settings.artifacts_dir / joint_with_measurements
    artifact_dir.mkdir(parents=True, exist_ok=True)
    image = np.full((40, 60, 3), 200, dtype=np.uint8)
    cv2.imwrite(str(artifact_dir / "contaminant.png"), image)

    with_image = client.get(f"/fichas/{joint_with_measurements}.pdf")

    assert with_image.status_code == 200
    assert with_image.content.startswith(b"%PDF-")
    # The raster really is embedded: an image XObject exists in the document
    # that was absent from the very same ficha rendered a moment earlier. This
    # is also the only assertion that proves `libgdk-pixbuf` decoded the file
    # rather than WeasyPrint quietly dropping an unloadable image.
    assert b"/Image" not in without_image.content
    assert b"/Image" in with_image.content


# --- report context: POST with the data the client already holds ------------------------


def _context_body():
    return {
        "inspection": {
            "component_manufacturer": "Talleres Norte S.A.",
            "inspector_name": "A. Rojas",
            "inspection_date": "2026-12-11",
            "inspector_verdict": "RECHAZADO",
        },
        "capture_conditions": {"illuminance_lx": 120, "viewing_distance_mm": 450, "viewing_angle_deg": 45},
        "inferences": [
            {
                "model": "weld", "backend": "onnx", "image_width": 200, "image_height": 100,
                "detections": [
                    {"class_id": 3, "class_name": "Good Welding", "confidence": 0.99,
                     "bbox": [10, 10, 60, 40]}
                ],
                "provenance": {
                    "model_name": "welding_model.onnx", "backend": "onnx",
                    "model_sha256": "a" * 64, "confidence_threshold": 0.25, "iou_threshold": 0.7,
                    "image_sha256": "b" * 64, "app_version": "0.1.0",
                },
            }
        ],
    }


def test_post_with_an_unknown_joint_is_a_404(client):
    response = client.post(f"/fichas/{new_id()}.pdf", json=_context_body())

    assert response.status_code == 404


def test_post_with_a_malformed_joint_id_is_rejected(client):
    response = client.post("/fichas/..%2Fx.pdf", json={})

    assert response.status_code in (404, 422)


def test_post_with_an_invalid_context_is_a_422(client, joint_with_measurements):
    response = client.post(
        f"/fichas/{joint_with_measurements}.pdf",
        json={"capture_conditions": {"illuminance_lx": -1}},
    )

    assert response.status_code == 422


@requires_weasyprint
def test_post_returns_a_pdf_and_persists_the_context_in_the_record(
    client, api_db, joint_with_measurements
):
    response = client.post(f"/fichas/{joint_with_measurements}.pdf", json=_context_body())

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    record = fichas_store.get_ficha(api_db, joint_with_measurements)
    payload = json.loads(record.payload_json)
    assert payload["context"]["capture_notice"].startswith(
        "Condiciones de observación fuera de ISO 17637"
    )
    assert payload["context"]["provenance"][0]["lines"]["SHA-256 del modelo"] == "a" * 64


@requires_weasyprint
def test_post_with_an_empty_body_matches_the_plain_get_flow(client, joint_with_measurements):
    response = client.post(f"/fichas/{joint_with_measurements}.pdf", json={})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")


@requires_weasyprint
def test_get_still_works_and_prints_the_thirteen_fields_as_not_registered(
    client, api_db, joint_with_measurements
):
    assert client.get(f"/fichas/{joint_with_measurements}.pdf").status_code == 200

    payload = json.loads(fichas_store.get_ficha(api_db, joint_with_measurements).payload_json)

    assert len(payload["context"]["iso17637"]) == 13
    assert payload["context"]["capture_notice"] is None


def test_post_persists_the_context_even_where_the_pdf_engine_is_stubbed(
    client, api_db, joint_with_measurements, monkeypatch
):
    """Runs on hosts without Pango: only the PDF conversion is replaced."""
    from api.services import ficha_service

    seen = {}

    def fake_pdf(html, *, base_url=None):
        seen["html"] = html
        return b"%PDF-1.7 stub\n%%EOF"

    monkeypatch.setattr(ficha_service, "render_pdf", fake_pdf)

    response = client.post(f"/fichas/{joint_with_measurements}.pdf", json=_context_body())

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    html = seen["html"]
    assert "Talleres Norte S.A." in html
    assert "Condiciones de observación fuera de ISO 17637" in html
    assert "Cordón localizado" in html
    assert "a" * 64 in html  # model hash from the provenance of the inference
    payload = json.loads(fichas_store.get_ficha(api_db, joint_with_measurements).payload_json)
    assert payload["context"]["iso17637_recorded"] >= 3
    assert payload["context"]["provenance"][0]["title"] == "Modelo del cordón"


def test_get_prints_every_iso_field_as_not_registered_through_the_same_pipeline(
    client, joint_with_measurements, monkeypatch
):
    from api.services import ficha_service

    seen = {}
    monkeypatch.setattr(
        ficha_service, "render_pdf", lambda html, *, base_url=None: seen.setdefault("html", html).encode()
    )

    assert client.get(f"/fichas/{joint_with_measurements}.pdf").status_code == 200

    assert "Campos registrados: 2 de 13" in seen["html"]  # identity + the module rule exceedance
