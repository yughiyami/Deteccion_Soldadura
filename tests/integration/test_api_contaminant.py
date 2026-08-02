"""`POST /contaminant?pattern_id=` wired to `modules.contaminant`.

Spec: `inspection-api` — "Module A (Contaminant Detection) Endpoint".
"""

from __future__ import annotations

import uuid

import pytest

from modules.contaminant import CAUSE_MARKER_NOT_FOUND_IN_CAPTURE, Verdict
from tests.integration.conftest import upload
from tests.unit.fixtures import contaminant as fx

pytestmark = pytest.mark.integration


@pytest.fixture
def pattern_id(client):
    response = client.post(
        "/patterns",
        files=upload(fx.golden_pattern_image(), "pattern.png"),
        data={
            "material": "A36",
            "lote": "L-001",
            "roi": ",".join(str(v) for v in fx.ROI),
            "critical_zone": ",".join(str(v) for v in fx.CRITICAL_ZONE),
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def post(client, image, pattern_id, **form):
    """`pattern_id` is a QUERY parameter per the spec; the rest is form data."""
    return client.post(
        "/contaminant",
        files=upload(image),
        params={"pattern_id": pattern_id},
        data=form,
    )


# --- Scenario: Valid capture and pattern id submitted --------------------


def test_clean_capture_is_aprobado(client, pattern_id) -> None:
    response = post(client, fx.clean_capture(), pattern_id)

    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == Verdict.APROBADO
    assert body["fired_rules"] == []
    assert body["cause"] is None
    assert body["global_area_pct"] is not None


def test_contaminated_capture_reports_rules_and_area_percentages(
    client, pattern_id
) -> None:
    capture = fx.contaminated_capture(global_pct=6.0)

    body = post(client, capture, pattern_id).json()

    assert body["verdict"] == Verdict.RECHAZADO
    assert body["fired_rules"]
    assert body["global_area_pct"] > 2.0


def test_no_medible_capture_reports_the_module_cause_verbatim(
    client, pattern_id
) -> None:
    body = post(client, fx.capture_without_marker(), pattern_id).json()

    assert body["verdict"] == Verdict.NO_MEDIBLE
    assert body["cause"] == CAUSE_MARKER_NOT_FOUND_IN_CAPTURE


def test_response_carries_server_generated_joint_and_measurement_ids(
    client, pattern_id
) -> None:
    body = post(client, fx.clean_capture(), pattern_id).json()

    assert uuid.UUID(body["joint_id"]).version == 4
    assert uuid.UUID(body["measurement_id"]).version == 4


def test_measurement_is_persisted_with_auto_provenance(
    client, api_db, pattern_id
) -> None:
    body = post(client, fx.clean_capture(), pattern_id).json()

    from api.storage import measurements as measurements_store

    record = measurements_store.get_measurement(api_db, body["measurement_id"])
    assert record.provenance == "auto"
    assert record.kind == "contaminant"
    assert record.joint_id == body["joint_id"]


def test_a_supplied_joint_id_groups_measurements(client, pattern_id) -> None:
    first = post(client, fx.clean_capture(), pattern_id).json()

    second = post(
        client, fx.clean_capture(seed=7), pattern_id, joint_id=first["joint_id"]
    ).json()

    assert second["joint_id"] == first["joint_id"]
    assert second["measurement_id"] != first["measurement_id"]


# --- Error mapping --------------------------------------------------------


def test_unknown_pattern_id_is_a_404(client) -> None:
    response = post(client, fx.clean_capture(), str(uuid.uuid4()))

    assert response.status_code == 404


def test_non_uuid_pattern_id_is_a_422_and_is_not_echoed(client) -> None:
    response = post(client, fx.clean_capture(), "../../etc/passwd")

    assert response.status_code == 422
    assert "etc/passwd" not in response.text


def test_missing_pattern_id_is_a_422(client) -> None:
    assert client.post("/contaminant", files=upload(fx.clean_capture())).status_code == 422
