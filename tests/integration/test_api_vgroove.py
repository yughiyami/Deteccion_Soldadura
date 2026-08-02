"""`POST /vgroove` wired to `modules.vgroove`.

Spec: `inspection-api` — "Module B (V-Groove Metrology) Endpoint".
"""

from __future__ import annotations

import uuid

import pytest

from modules.vgroove import CAUSE_IMAGE_BLURRY, Verdict
from tests.integration.conftest import upload
from tests.unit.fixtures import vgroove as fx

pytestmark = pytest.mark.integration


def post(client, image, **overrides):
    x, y, w, h = fx.roi_bbox()
    data = {"bbox_x": x, "bbox_y": y, "bbox_w": w, "bbox_h": h}
    data.update(overrides)
    return client.post("/vgroove", files=upload(image), data=data)


# --- Scenario: Valid capture submitted -----------------------------------


def test_in_range_capture_returns_angle_gap_k_and_verdict(client) -> None:
    response = post(client, fx.in_range_capture())

    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == Verdict.APROBADO
    assert 55.0 <= body["angle_deg"] <= 65.0
    assert 2.0 <= body["root_gap_mm"] <= 3.0
    assert body["K_px_mm"] == pytest.approx(fx.expected_k_px_mm(), rel=0.05)
    assert body["cause"] is None


def test_out_of_range_capture_is_rechazado_with_rule_attribution(client) -> None:
    body = post(client, fx.angle_out_of_range_capture()).json()

    assert body["verdict"] == Verdict.RECHAZADO
    assert body["fired_rules"]


def test_no_medible_capture_returns_the_module_cause(client) -> None:
    body = post(client, fx.blurry_capture()).json()

    assert body["verdict"] == Verdict.NO_MEDIBLE
    assert body["cause"] == CAUSE_IMAGE_BLURRY


def test_measurement_is_persisted_with_auto_provenance(client, api_db) -> None:
    body = post(client, fx.in_range_capture()).json()

    from api.storage import measurements as measurements_store

    record = measurements_store.get_measurement(api_db, body["measurement_id"])
    assert record.kind == "vgroove"
    assert record.provenance == "auto"
    assert uuid.UUID(body["joint_id"]).version == 4


# --- Bounding box is REQUIRED (sole ROI source) --------------------------


def test_missing_bounding_box_is_a_422(client) -> None:
    response = client.post("/vgroove", files=upload(fx.in_range_capture()))

    assert response.status_code == 422


def test_non_positive_bounding_box_is_a_422(client) -> None:
    response = post(client, fx.in_range_capture(), bbox_w=0)

    assert response.status_code == 422
