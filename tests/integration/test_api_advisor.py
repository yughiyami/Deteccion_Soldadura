"""Pre-weld advisor endpoints: `GET /advisor/options`, `POST /advisor/recommendation`.

The advisor is stateless: no database, no storage. Invalid input is a 422 and
must never become a 500, including non-finite numbers that JSON-serialisation of
the rejected input could choke on.
"""

from __future__ import annotations

import json

import pytest
from fastapi.routing import APIRoute

from modules.preweld_advisor import MaterialId, recommend

pytestmark = pytest.mark.integration

URL = "/advisor/recommendation"
VALID = {"material": "astm_a36", "load": "dinamica", "thickness_mm": 10}


def raw_post(client, body: str):
    return client.post(URL, content=body, headers={"content-type": "application/json"})


# --- GET /advisor/options -------------------------------------------------------------


def test_options_lists_materials_loads_and_limits(client):
    response = client.get("/advisor/options")

    assert response.status_code == 200
    body = response.json()
    assert {m["id"] for m in body["materials"]} == {m.value for m in MaterialId}
    assert all(m["label"] for m in body["materials"])
    assert [load["id"] for load in body["loads"]] == ["estatica", "dinamica", "estructural"]
    assert [load["label"] for load in body["loads"]] == ["Estática", "Dinámica", "Estructural"]
    assert body["contaminants"] == ["OXIDO", "ACEITE"]
    assert body["thickness_max_mm"] == 300.0


# --- POST /advisor/recommendation: happy path ---------------------------------------


def test_recommendation_matches_the_module_output(client):
    response = client.post(URL, json=VALID)

    assert response.status_code == 200
    body = response.json()
    expected = recommend("astm_a36", "dinamica", 10).to_dict()
    assert body == json.loads(json.dumps(expected))
    assert body["primary"]["designation"] == "E7018"
    preheat = body["primary"]["preheat"]
    assert preheat["status"] == "no_requerido"
    assert preheat["minimum_c"]["minimum"] is None
    assert preheat["minimum_c"]["maximum"] is None
    assert "No requiere precalentamiento" in preheat["minimum_c"]["reason"]
    assert body["disclaimer"]
    assert {s["id"] for s in body["sources"]} >= {"ufc_3_320_01a"}


def test_optional_inputs_are_accepted_and_echoed(client):
    response = client.post(
        URL,
        json={
            **VALID,
            "load": "estatica",
            "thickness_mm": 4,
            "base_metal_temp_c": -5,
            "contaminant": "ACEITE",
            "galvanized": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["primary"]["designation"] == "E6013"
    assert body["primary"]["preheat"]["minimum_c"]["minimum"] == 21.0
    assert body["process_advice"][0]["code"] == "LIMPIEZA_ACEITE"
    assert body["galvanized"] is True
    assert body["contaminant"] == "ACEITE"


def test_nulls_keep_their_reason_over_the_wire(client):
    body = client.post(URL, json={**VALID, "material": "astm_a514", "thickness_mm": 70}).json()

    minimum = body["primary"]["preheat"]["minimum_c"]
    assert minimum["minimum"] is None
    assert "sin dato verificado" in minimum["reason"]


def test_the_advisor_touches_no_database(client):
    routes = {
        route.path: route
        for route in client.app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/advisor")
    }
    assert set(routes) == {"/advisor/options", "/advisor/recommendation"}
    for route in routes.values():
        assert not route.dependant.dependencies, route.path


# --- POST /advisor/recommendation: 422 for bad input ------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"material": "astm_a36", "load": "estatica"},  # no thickness
        {**VALID, "material": "unobtainium"},
        {**VALID, "load": "static"},
        {**VALID, "contaminant": "AGUA"},
        {**VALID, "contaminant": "oxido"},
        {**VALID, "thickness_mm": "10"},
        {**VALID, "thickness_mm": None},
        {**VALID, "thickness_mm": True},
        {**VALID, "thickness_mm": 0},
        {**VALID, "thickness_mm": -3},
        {**VALID, "thickness_mm": 300.01},
        {**VALID, "base_metal_temp_c": 1000},
        {**VALID, "base_metal_temp_c": "frio"},
        {**VALID, "galvanized": "yes"},
        {**VALID, "low_temperature_service": 1},
        {**VALID, "unexpected": 1},
        {**VALID, "material": ["astm_a36"]},
    ],
)
def test_invalid_payloads_are_422(client, payload):
    response = client.post(URL, json=payload)

    assert response.status_code == 422, response.text
    assert "detail" in response.json()


def test_a_non_object_body_is_422(client):
    assert raw_post(client, "[1, 2]").status_code == 422
    assert raw_post(client, "not json").status_code == 422


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_thickness_is_422_not_500(client, literal):
    response = raw_post(
        client, f'{{"material": "astm_a36", "load": "estatica", "thickness_mm": {literal}}}'
    )

    assert response.status_code == 422, response.text
    assert response.json()["detail"]


@pytest.mark.parametrize("literal", ["NaN", "Infinity"])
def test_non_finite_temperature_is_422_not_500(client, literal):
    response = raw_post(
        client,
        '{"material": "astm_a36", "load": "estatica", "thickness_mm": 5, '
        f'"base_metal_temp_c": {literal}}}',
    )

    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    "field",
    ["unexpected", "material", "load", "contaminant", "galvanized", "low_temperature_service"],
)
@pytest.mark.parametrize("literal", ["NaN", "Infinity"])
def test_non_finite_values_in_rejected_fields_do_not_break_the_422(client, field, literal):
    """The validation error echoes the rejected input; NaN there must not 500."""
    members = {"material": '"astm_a36"', "load": '"estatica"', "thickness_mm": "5"}
    members[field] = literal
    body = "{" + ", ".join(f'"{key}": {value}' for key, value in members.items()) + "}"

    response = raw_post(client, body)

    assert response.status_code == 422, response.text
    assert "detail" in response.json()


def test_a_wrong_method_is_405(client):
    assert client.get(URL).status_code == 405
    assert client.post("/advisor/options").status_code == 405
