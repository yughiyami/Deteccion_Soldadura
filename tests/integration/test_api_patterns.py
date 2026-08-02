"""`POST /patterns` and `GET /patterns?material=&lote=`.

Spec: `inspection-api` — "Golden Pattern Management Endpoints", all 3 scenarios.
"""

from __future__ import annotations

import uuid

import pytest

from tests.integration.conftest import upload
from tests.unit.fixtures import contaminant as fx

pytestmark = pytest.mark.integration


def create(client, *, material="A36", lote="L-001", seed=0, with_marker=True, **extra):
    image = fx.golden_pattern_image(seed=seed, with_marker=with_marker)
    data = {"material": material, "lote": lote, **extra}
    return client.post("/patterns", files=upload(image, "pattern.png"), data=data)


# --- Scenario: Client creates a new pattern ------------------------------


def test_create_returns_the_new_pattern_id_and_capture_date(client) -> None:
    response = create(client)

    assert response.status_code == 201
    body = response.json()
    assert uuid.UUID(body["id"]).version == 4
    assert body["capture_date"]
    assert body["material"] == "A36" and body["lote"] == "L-001"


def test_create_persists_the_pattern_row(client, api_db) -> None:
    pattern_id = create(client).json()["id"]

    from api.storage import patterns as patterns_store

    assert patterns_store.get_pattern(api_db, pattern_id) is not None


def test_create_stores_the_reference_image_asset(client, settings) -> None:
    pattern_id = create(client).json()["id"]

    assert (settings.pattern_assets_dir / f"{pattern_id}.png").is_file()
    assert (settings.pattern_assets_dir / f"{pattern_id}.json").is_file()


def test_roi_and_critical_zone_round_trip(client, settings) -> None:
    body = create(
        client,
        roi=",".join(str(v) for v in fx.ROI),
        critical_zone=",".join(str(v) for v in fx.CRITICAL_ZONE),
    ).json()

    from api.services import pattern_service

    assets = pattern_service.read_assets(settings, body["id"])
    assert tuple(assets["roi"]) == tuple(fx.ROI)
    assert tuple(assets["critical_zone"]) == tuple(fx.CRITICAL_ZONE)


def test_malformed_roi_is_a_422(client) -> None:
    response = create(client, roi="1,2,3")

    assert response.status_code == 422
    assert "roi" in response.json()["detail"].lower()


# --- Scenario: rejected — no ArUco marker in reference image -------------


def test_reference_without_marker_is_rejected_with_422_and_the_reason(
    client,
) -> None:
    response = create(client, with_marker=False)

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "no ArUco marker in reference image — pattern not stored"
    )


def test_rejected_pattern_is_not_persisted(client, api_db, settings) -> None:
    create(client, with_marker=False)

    assert client.get("/patterns").json() == []
    count = api_db.connection().execute("SELECT count(*) FROM patterns").fetchone()[0]
    assert count == 0
    assert not list(settings.pattern_assets_dir.glob("*.png"))


# --- Scenario: Client lists patterns for a material/lote -----------------


def test_list_filters_by_material_and_lote(client) -> None:
    a = create(client, material="A36", lote="L-001").json()["id"]
    b = create(client, material="A36", lote="L-002", seed=1).json()["id"]
    c = create(client, material="S355", lote="L-001", seed=2).json()["id"]

    ids = lambda params: [p["id"] for p in client.get("/patterns", params=params).json()]

    assert set(ids({})) == {a, b, c}
    assert set(ids({"material": "A36"})) == {a, b}
    assert ids({"material": "A36", "lote": "L-002"}) == [b]
    assert set(ids({"lote": "L-001"})) == {a, c}
    assert ids({"material": "unknown"}) == []


def test_list_returns_id_and_capture_date(client) -> None:
    create(client)

    entry = client.get("/patterns").json()[0]

    assert entry["id"] and entry["capture_date"]
