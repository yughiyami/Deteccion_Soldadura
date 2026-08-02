"""`POST /recovery/{measurement_id}/attempt` and `.../manual`.

Spec: `measurement-recovery` — "Recapture Attempt Limit", "Manual Inspector
Entry", "Provenance Tracking"; surfaced over HTTP per `inspection-api`.
Design: the Slice 2 state machine is the single source of policy; the router
only maps its exceptions onto status codes (409 locked, 404 unknown).
"""

from __future__ import annotations

import uuid

import pytest

from api.storage import recovery as recovery_store
from tests.integration.conftest import upload
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.integration


def _vgroove(client, image, **overrides):
    x, y, w, h = fx.roi_bbox()
    data = {"bbox_x": x, "bbox_y": y, "bbox_w": w, "bbox_h": h, **overrides}
    return client.post("/vgroove", files=upload(image), data=data).json()


@pytest.fixture
def unmeasurable(client):
    """A persisted NO MEDIBLE vgroove measurement to recover from."""
    return _vgroove(client, fx.blurry_capture())


def attempt(client, measurement_id, image, **overrides):
    x, y, w, h = fx.roi_bbox()
    data = {"bbox_x": x, "bbox_y": y, "bbox_w": w, "bbox_h": h, **overrides}
    return client.post(
        f"/recovery/{measurement_id}/attempt", files=upload(image), data=data
    )


# --- Recapture attempts ---------------------------------------------------


def test_failed_attempt_increments_the_counter_and_stores_the_cause(
    client, unmeasurable
) -> None:
    response = attempt(client, unmeasurable["measurement_id"], fx.blurry_capture())

    assert response.status_code == 200
    body = response.json()
    assert body["attempts"] == 1
    assert body["unlocked_manual"] is False
    assert body["last_cause"] == unmeasurable["cause"]


def test_manual_entry_unlocks_only_after_three_failed_attempts(
    client, unmeasurable
) -> None:
    measurement_id = unmeasurable["measurement_id"]
    seen = []
    for _ in range(recovery_store.MAX_RECAPTURE_ATTEMPTS):
        seen.append(attempt(client, measurement_id, fx.blurry_capture()).json())

    assert [s["attempts"] for s in seen] == [1, 2, 3]
    assert [s["unlocked_manual"] for s in seen] == [False, False, True]


def test_successful_attempt_records_a_new_measurement_and_no_failure(
    client, unmeasurable
) -> None:
    response = attempt(
        client, unmeasurable["measurement_id"], fx.in_range_capture()
    )

    body = response.json()
    assert body["attempts"] == 0
    assert body["measurement"]["verdict"] == "APROBADO"
    assert body["measurement"]["measurement_id"] != unmeasurable["measurement_id"]


def test_attempt_on_unknown_measurement_is_a_404(client) -> None:
    response = attempt(client, str(uuid.uuid4()), fx.blurry_capture())

    assert response.status_code == 404


def test_attempt_with_a_non_uuid_id_is_a_422(client) -> None:
    response = attempt(client, "not-a-uuid", fx.blurry_capture())

    assert response.status_code == 422


# --- Manual inspector entry ----------------------------------------------


def _exhaust(client, measurement_id):
    for _ in range(recovery_store.MAX_RECAPTURE_ATTEMPTS):
        attempt(client, measurement_id, fx.blurry_capture())


def test_manual_entry_before_the_limit_is_a_409(client, unmeasurable) -> None:
    response = client.post(
        f"/recovery/{unmeasurable['measurement_id']}/manual",
        json={"value": {"angle_deg": 60.0, "root_gap_mm": 2.5}},
    )

    assert response.status_code == 409
    assert "locked" in response.json()["detail"].lower()


def test_manual_entry_after_the_limit_records_a_manual_measurement(
    client, api_db, unmeasurable
) -> None:
    measurement_id = unmeasurable["measurement_id"]
    _exhaust(client, measurement_id)

    response = client.post(
        f"/recovery/{measurement_id}/manual",
        json={"value": {"angle_deg": 60.0, "root_gap_mm": 2.5}},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["provenance"] == "manual"
    assert body["verdict"] == "APROBADO"
    assert body["fired_rules"] == []

    from api.storage import measurements as measurements_store

    stored = measurements_store.get_measurement(api_db, body["measurement_id"])
    assert stored.provenance == "manual"
    assert stored.value["angle_deg"] == 60.0


def test_manual_entry_applies_the_same_acceptance_rules(client, unmeasurable) -> None:
    measurement_id = unmeasurable["measurement_id"]
    _exhaust(client, measurement_id)

    body = client.post(
        f"/recovery/{measurement_id}/manual",
        json={"value": {"angle_deg": 40.0, "root_gap_mm": 2.5}},
    ).json()

    assert body["verdict"] == "RECHAZADO"
    assert body["fired_rules"]


def test_manual_entry_on_unknown_measurement_is_a_404(client) -> None:
    response = client.post(
        f"/recovery/{uuid.uuid4()}/manual",
        json={"value": {"angle_deg": 60.0, "root_gap_mm": 2.5}},
    )

    assert response.status_code == 404


def test_manual_entry_missing_required_fields_is_a_422(client, unmeasurable) -> None:
    measurement_id = unmeasurable["measurement_id"]
    _exhaust(client, measurement_id)

    response = client.post(
        f"/recovery/{measurement_id}/manual", json={"value": {"angle_deg": 60.0}}
    )

    assert response.status_code == 422
