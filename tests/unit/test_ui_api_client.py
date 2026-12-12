"""Thin-client HTTP contract tests (Slice 4a, tasks 4a.1-4a.3).

Spec: `welding-inspection` (Deployment), `inspection-api` (all endpoints),
`measurement-recovery` (Guided Recapture on NO MEDIBLE).

These run against an `httpx.MockTransport`, so they assert the EXACT request the
UI puts on the wire (path, query, multipart field names, JSON body) against the
Slice 3a router signatures — without a live server and without importing
Streamlit. If a router parameter is renamed, one of these fails.
"""

from __future__ import annotations

import json

import httpx
import pytest

from ui.api_client import ApiClient, ApiError

pytestmark = pytest.mark.unit

PNG = b"\x89PNG\r\n\x1a\n-not-a-real-image"


def client_recording(into: list, response: httpx.Response) -> ApiClient:
    """An ApiClient whose transport records the request and replays `response`."""

    def handler(request: httpx.Request) -> httpx.Response:
        into.append(request)
        return response

    transport = httpx.MockTransport(handler)
    return ApiClient(
        "http://api:8000", client=httpx.Client(transport=transport, base_url="http://api:8000")
    )


def json_response(payload, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code, json=payload)


# --- health ---------------------------------------------------------------


def test_health_round_trips_the_health_endpoint():
    seen: list = []
    api = client_recording(seen, json_response({"status": "ok", "workers": 1}))

    assert api.health() == {"status": "ok", "workers": 1}
    assert seen[0].url.path == "/health"
    assert seen[0].method == "GET"


# --- Requirement: Golden Pattern Management Endpoints ---------------------


def test_list_patterns_sends_material_and_lote_as_query_filters():
    seen: list = []
    api = client_recording(seen, json_response([{"id": "abc", "material": "A36"}]))

    patterns = api.list_patterns(material="A36", lote="L1")

    assert patterns[0]["id"] == "abc"
    assert seen[0].url.path == "/patterns"
    assert dict(seen[0].url.params) == {"material": "A36", "lote": "L1"}


def test_list_patterns_omits_empty_filters():
    seen: list = []
    api = client_recording(seen, json_response([]))

    api.list_patterns(material="", lote=None)

    assert dict(seen[0].url.params) == {}


def test_create_pattern_posts_multipart_with_the_router_field_names():
    seen: list = []
    api = client_recording(seen, json_response({"id": "p1"}, status_code=201))

    api.create_pattern(
        image_bytes=PNG,
        filename="ref.png",
        material="A36",
        lote="L1",
        roi="10,10,100,100",
    )

    request = seen[0]
    assert request.method == "POST"
    assert request.url.path == "/patterns"
    body = request.content
    for field in (b'name="file"', b'name="material"', b'name="lote"', b'name="roi"'):
        assert field in body
    assert b"critical_zone" not in body  # not supplied -> not sent


def test_a_rejected_pattern_capture_raises_apierror_with_the_verbatim_detail():
    """422 is the ArUco capture-time rejection; the UI must show it, not a 500."""
    seen: list = []
    api = client_recording(
        seen,
        json_response({"detail": "no ArUco marker in reference image"}, status_code=422),
    )

    with pytest.raises(ApiError) as excinfo:
        api.create_pattern(image_bytes=PNG, filename="ref.png", material="A36", lote="L1")

    assert excinfo.value.status_code == 422
    assert excinfo.value.detail == "no ArUco marker in reference image"


def test_apierror_falls_back_to_the_body_when_there_is_no_detail_key():
    seen: list = []
    api = client_recording(seen, httpx.Response(500, text="boom"))

    with pytest.raises(ApiError) as excinfo:
        api.health()

    assert excinfo.value.status_code == 500
    assert "boom" in excinfo.value.detail


# --- Requirement: Module A / Module B endpoints ---------------------------


def test_inspect_contaminant_sends_pattern_id_as_query_and_file_as_multipart():
    seen: list = []
    api = client_recording(seen, json_response({"verdict": "APROBADO"}))

    api.inspect_contaminant(image_bytes=PNG, filename="cap.png", pattern_id="p1")

    request = seen[0]
    assert request.url.path == "/contaminant"
    assert dict(request.url.params) == {"pattern_id": "p1"}
    assert b'name="file"' in request.content
    assert b'name="joint_id"' not in request.content


def test_inspect_contaminant_echoes_a_known_joint_id_as_a_form_field():
    seen: list = []
    api = client_recording(seen, json_response({"verdict": "APROBADO"}))

    api.inspect_contaminant(
        image_bytes=PNG, filename="cap.png", pattern_id="p1", joint_id="j1"
    )

    assert b'name="joint_id"' in seen[0].content


def test_inspect_vgroove_explodes_the_bbox_into_the_four_form_fields():
    seen: list = []
    api = client_recording(seen, json_response({"verdict": "APROBADO"}))

    api.inspect_vgroove(image_bytes=PNG, filename="cap.png", bbox=(5, 6, 70, 80))

    body = seen[0].content
    assert seen[0].url.path == "/vgroove"
    for field in (b'name="bbox_x"', b'name="bbox_y"', b'name="bbox_w"', b'name="bbox_h"'):
        assert field in body


def test_infer_targets_the_named_model_route():
    seen: list = []
    api = client_recording(seen, json_response({"model": "surface", "detections": []}))

    api.infer("surface", image_bytes=PNG, filename="s.png")

    assert seen[0].url.path == "/inference/surface"


def test_infer_rejects_an_unknown_model_before_any_request():
    seen: list = []
    api = client_recording(seen, json_response({}))

    with pytest.raises(ValueError):
        api.infer("nope", image_bytes=PNG, filename="s.png")

    assert seen == []


# --- Requirement: Guided Recapture on NO MEDIBLE --------------------------


def test_recovery_attempt_posts_to_the_measurement_scoped_path():
    seen: list = []
    api = client_recording(
        seen,
        json_response(
            {
                "measurement_id": "m1",
                "attempts": 1,
                "unlocked_manual": False,
                "last_cause": "image blurry",
                "verdict": "NO MEDIBLE",
            }
        ),
    )

    state = api.recovery_attempt(
        "m1", image_bytes=PNG, filename="retry.png", bbox=(1, 2, 3, 4)
    )

    assert seen[0].url.path == "/recovery/m1/attempt"
    assert state["last_cause"] == "image blurry"
    assert b'name="bbox_w"' in seen[0].content


def test_recovery_attempt_sends_pattern_id_for_a_contaminant_retry():
    seen: list = []
    api = client_recording(seen, json_response({"attempts": 2}))

    api.recovery_attempt("m1", image_bytes=PNG, filename="retry.png", pattern_id="p1")

    body = seen[0].content
    assert b'name="pattern_id"' in body
    assert b'name="bbox_x"' not in body


def test_manual_entry_posts_the_value_object_as_json():
    seen: list = []
    api = client_recording(
        seen, json_response({"measurement_id": "m2", "provenance": "manual"}, 201)
    )

    api.recovery_manual("m1", {"angle_deg": 60.0, "root_gap_mm": 2.5})

    request = seen[0]
    assert request.url.path == "/recovery/m1/manual"
    assert json.loads(request.content) == {
        "value": {"angle_deg": 60.0, "root_gap_mm": 2.5}
    }


def test_manual_entry_while_still_locked_surfaces_the_409_verbatim():
    seen: list = []
    api = client_recording(
        seen, json_response({"detail": "1 of 3 recapture attempts used"}, 409)
    )

    with pytest.raises(ApiError) as excinfo:
        api.recovery_manual("m1", {"global_area_pct": 1.0})

    assert excinfo.value.status_code == 409
    assert excinfo.value.detail == "1 of 3 recapture attempts used"


# --- fichas ---------------------------------------------------------------


def test_build_ficha_posts_the_context_as_json_and_returns_the_pdf_bytes():
    seen: list = []
    api = client_recording(
        seen, httpx.Response(200, content=b"%PDF-1.7 fake", headers={"content-type": "application/pdf"})
    )

    pdf = api.build_ficha("j1", {"inspection": {"testing_body": "Lab"}, "inferences": []})

    request = seen[0]
    assert request.method == "POST"
    assert request.url.path == "/fichas/j1.pdf"
    assert json.loads(request.content) == {"inspection": {"testing_body": "Lab"}, "inferences": []}
    assert pdf == b"%PDF-1.7 fake"


def test_build_ficha_raises_apierror_with_the_verbatim_detail():
    seen: list = []
    api = client_recording(seen, json_response({"detail": "no inspection data for this joint"}, 404))

    with pytest.raises(ApiError) as excinfo:
        api.build_ficha("j1", {})

    assert excinfo.value.status_code == 404
    assert excinfo.value.detail == "no inspection data for this joint"


def test_ficha_url_is_built_from_the_base_url():
    api = ApiClient("http://api:8000")

    assert api.ficha_url("j1") == "http://api:8000/fichas/j1.pdf"


def test_base_url_trailing_slashes_do_not_double_up():
    api = ApiClient("http://api:8000/")

    assert api.ficha_url("j1") == "http://api:8000/fichas/j1.pdf"


def test_the_ficha_link_uses_the_browser_facing_url_when_one_is_configured():
    """`http://api:8000` resolves inside the compose network, not in the browser.

    The ficha link is an anchor the OPERATOR clicks, so it must be the published
    host address, while every request this process makes still goes to the
    service name.
    """
    api = ApiClient("http://api:8000", public_base_url="http://localhost:8000/")

    assert api.base_url == "http://api:8000"
    assert api.ficha_url("j1") == "http://localhost:8000/fichas/j1.pdf"


def test_the_browser_facing_url_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("INSPECTION_API_PUBLIC_URL", "http://welding.local:8000")

    assert ApiClient("http://api:8000").ficha_url("j1") == (
        "http://welding.local:8000/fichas/j1.pdf"
    )


# --- pre-weld advisor -----------------------------------------------------------


def test_advisor_options_gets_the_options_route():
    seen: list = []
    payload = {"materials": [{"id": "astm_a36", "label": "ASTM A36"}], "loads": []}
    api = client_recording(seen, json_response(payload))

    assert api.advisor_options() == payload
    assert seen[0].method == "GET"
    assert seen[0].url.path == "/advisor/options"


def test_recommend_preweld_posts_the_required_fields_as_json():
    seen: list = []
    api = client_recording(seen, json_response({"primary": {"designation": "E7018"}}))

    result = api.recommend_preweld(material="astm_a36", load="dinamica", thickness_mm=10)

    assert result["primary"]["designation"] == "E7018"
    request = seen[0]
    assert request.method == "POST"
    assert request.url.path == "/advisor/recommendation"
    assert request.headers["content-type"].startswith("application/json")
    # Optional fields that were not given are not sent; flags always are.
    assert json.loads(request.content) == {
        "material": "astm_a36",
        "load": "dinamica",
        "thickness_mm": 10,
        "low_temperature_service": False,
        "galvanized": False,
    }


def test_recommend_preweld_sends_every_optional_field_when_given():
    seen: list = []
    api = client_recording(seen, json_response({}))

    api.recommend_preweld(
        material="aisi_4140",
        load="estructural",
        thickness_mm=25.5,
        base_metal_temp_c=-4.5,
        low_temperature_service=True,
        contaminant="ACEITE",
        galvanized=True,
    )

    assert json.loads(seen[0].content) == {
        "material": "aisi_4140",
        "load": "estructural",
        "thickness_mm": 25.5,
        "base_metal_temp_c": -4.5,
        "low_temperature_service": True,
        "contaminant": "ACEITE",
        "galvanized": True,
    }


def test_recommend_preweld_keeps_a_zero_temperature():
    """0 degrees C is a real value, not 'unknown'."""
    seen: list = []
    api = client_recording(seen, json_response({}))

    api.recommend_preweld(
        material="astm_a36", load="estatica", thickness_mm=5, base_metal_temp_c=0
    )

    assert json.loads(seen[0].content)["base_metal_temp_c"] == 0


def test_recommend_preweld_422_surfaces_the_spanish_detail_verbatim():
    seen: list = []
    api = client_recording(
        seen,
        json_response({"detail": "El espesor debe ser mayor que 0 mm."}, status_code=422),
    )

    with pytest.raises(ApiError) as excinfo:
        api.recommend_preweld(material="astm_a36", load="estatica", thickness_mm=0)

    assert excinfo.value.status_code == 422
    assert excinfo.value.detail == "El espesor debe ser mayor que 0 mm."


# --- acceptance criteria ----------------------------------------------------------


def test_acceptance_criteria_gets_the_criteria_route():
    seen: list = []
    payload = {"standard": "AWS D1.1", "vgroove": {}, "contaminant": {}}
    api = client_recording(seen, json_response(payload))

    assert api.acceptance_criteria() == payload
    assert seen[0].method == "GET"
    assert seen[0].url.path == "/acceptance-criteria"
