"""The basic GET must never replace the full ficha stored by a POST."""

from __future__ import annotations

import json

import pytest

from api.services import ficha_service
from api.storage import fichas as fichas_store
from api.storage import measurements as measurements_store
from api.storage.ids import new_id
from modules.contaminant.result import ContaminantResult

pytestmark = pytest.mark.integration

BODY = {"inspection": {"inspector_name": "A. Rojas", "inspection_date": "2026-12-11"}}


@pytest.fixture
def joint(api_db, monkeypatch):
    monkeypatch.setattr(
        ficha_service, "render_pdf", lambda html, *, base_url=None: b"%PDF-" + html.encode()
    )
    joint_id = new_id()
    measurements_store.record_measurement(
        api_db,
        joint_id=joint_id,
        result=ContaminantResult(
            verdict="APROBADO", cause=None, fired_rules=[], global_area_pct=0.1, critical_area_pct=0.0
        ),
    )
    return joint_id


def _stored(api_db, settings, joint_id):
    payload = json.loads(fichas_store.get_ficha(api_db, joint_id).payload_json)
    return payload, (settings.artifacts_dir / joint_id / "ficha.pdf").read_bytes()


def test_a_get_after_a_post_keeps_the_full_record(client, api_db, settings, joint):
    assert client.post(f"/fichas/{joint}.pdf", json=BODY).status_code == 200
    before = _stored(api_db, settings, joint)

    basic = client.get(f"/fichas/{joint}.pdf")

    assert basic.status_code == 200 and b"A. Rojas" not in basic.content
    assert _stored(api_db, settings, joint) == before
    assert b"A. Rojas" in before[1]


def test_an_empty_post_does_not_replace_the_full_record_either(client, api_db, settings, joint):
    client.post(f"/fichas/{joint}.pdf", json=BODY)
    before = _stored(api_db, settings, joint)

    assert client.post(f"/fichas/{joint}.pdf", json={}).status_code == 200

    assert _stored(api_db, settings, joint) == before


def test_a_new_full_post_replaces_the_previous_one(client, api_db, settings, joint):
    client.post(f"/fichas/{joint}.pdf", json=BODY)
    client.post(f"/fichas/{joint}.pdf", json={"inspection": {"inspector_name": "B. Soto"}})

    assert b"B. Soto" in _stored(api_db, settings, joint)[1]


def test_a_basic_ficha_is_refreshed_and_then_upgraded(client, api_db, settings, joint):
    client.get(f"/fichas/{joint}.pdf")
    second = client.get(f"/fichas/{joint}.pdf")
    assert _stored(api_db, settings, joint)[1] == second.content

    client.post(f"/fichas/{joint}.pdf", json=BODY)
    assert b"A. Rojas" in _stored(api_db, settings, joint)[1]


def test_no_temporary_file_is_left_behind(client, settings, joint):
    client.post(f"/fichas/{joint}.pdf", json=BODY)

    assert [p.name for p in (settings.artifacts_dir / joint).iterdir()] == ["ficha.pdf"]


def test_an_infinite_coordinate_is_a_422_not_a_500(client, joint):
    body = (
        '{"inferences":[{"model":"weld","backend":"onnx","image_width":10,"image_height":10,'
        '"detections":[{"class_id":0,"class_name":"x","confidence":0.5,"bbox":[Infinity,0,1,1]}]}]}'
    )
    response = client.post(
        f"/fichas/{joint}.pdf", content=body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422


def test_a_giant_integer_thickness_is_a_422_not_a_500(client):
    body = '{"material":"astm_a36","load":"estatica","thickness_mm":1' + "0" * 400 + "}"
    response = client.post(
        "/advisor/recommendation", content=body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
