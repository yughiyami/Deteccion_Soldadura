"""Cross-cutting API contract guards: no auth, sync `def` routes only.

Spec: `inspection-api` — "No Authentication".
Design: ADR "Endpoint style" — sync `def` endpoints; FastAPI's threadpool is the
concurrency model, not asyncio.
"""

from __future__ import annotations

import inspect as inspect_module
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

from api.main import create_app

pytestmark = pytest.mark.integration

API_DIR = Path(__file__).resolve().parents[2] / "api"

EXPECTED_ROUTES = {
    ("POST", "/inference/surface"),
    ("POST", "/inference/weld"),
    ("POST", "/contaminant"),
    ("POST", "/vgroove"),
    ("POST", "/patterns"),
    ("GET", "/patterns"),
    ("GET", "/fichas/{joint_id}.pdf"),
    ("POST", "/fichas/{joint_id}.pdf"),
    ("POST", "/recovery/{measurement_id}/attempt"),
    ("POST", "/recovery/{measurement_id}/manual"),
    ("GET", "/advisor/options"),
    ("POST", "/advisor/recommendation"),
    ("GET", "/acceptance-criteria"),
}


def _api_routes():
    return [r for r in create_app().routes if isinstance(r, APIRoute)]


def test_every_specified_endpoint_is_mounted() -> None:
    mounted = {
        (method, route.path)
        for route in _api_routes()
        for method in route.methods
        if method not in {"HEAD", "OPTIONS"}
    }
    assert EXPECTED_ROUTES <= mounted, EXPECTED_ROUTES - mounted


# --- Requirement: No Authentication --------------------------------------


def test_no_auth_middleware_is_installed() -> None:
    app = create_app()
    names = [middleware.cls.__name__.lower() for middleware in app.user_middleware]
    assert not [n for n in names if "auth" in n], names


def test_no_endpoint_declares_a_security_dependency() -> None:
    for route in _api_routes():
        assert not route.dependant.security_requirements, route.path


def test_api_package_imports_no_security_helpers() -> None:
    """A grep-level guard: `fastapi.security` must not appear under `api/`."""
    offenders = [
        str(path.relative_to(API_DIR))
        for path in API_DIR.rglob("*.py")
        if "fastapi.security" in path.read_text(encoding="utf-8")
    ]
    assert not offenders, offenders


def test_any_client_may_call_an_endpoint_without_credentials(client) -> None:
    response = client.get("/patterns")

    assert response.status_code == 200
    assert "www-authenticate" not in response.headers


# --- ADR: sync `def` endpoints -------------------------------------------


def test_no_route_handler_is_async() -> None:
    offenders = [
        f"{route.path} -> {route.endpoint.__qualname__}"
        for route in _api_routes()
        if inspect_module.iscoroutinefunction(route.endpoint)
    ]
    assert not offenders, (
        "CV and ONNX work is CPU-bound and blocking; handlers must be sync "
        f"`def` so FastAPI runs them in its threadpool. Async handlers: {offenders}"
    )


def test_router_modules_contain_no_async_def_source() -> None:
    offenders = [
        str(path.relative_to(API_DIR))
        for path in (API_DIR / "routers").rglob("*.py")
        if "async def" in path.read_text(encoding="utf-8")
    ]
    assert not offenders, offenders
