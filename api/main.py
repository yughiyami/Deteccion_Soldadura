"""FastAPI application factory.

Spec: `inspection-api`. Design: Target Architecture (`api/` layout) and the ADRs
"Endpoint style" and "SQLite concurrency".

TWO THINGS THAT LOOK LIKE OMISSIONS AND ARE NOT
-----------------------------------------------
1. **There is no authentication middleware, anywhere.** That is the
   `inspection-api` "No Authentication" requirement: this service is deployed on
   a local/docker network only. Do not "fix" it here — changing it is a spec
   change. `tests/integration/test_api_contract.py` fails if auth middleware or a
   security dependency appears.
2. **Every route handler is a sync `def`.** CV and ONNX work is CPU-bound and
   blocking, so FastAPI's threadpool is the concurrency model (ADR "Endpoint
   style"). The same test fails on any `async def` handler.

Deployment: the process MUST run with `--workers 1` — see `api.runtime` and
`docker/api-entrypoint.sh`. The storage write lock is process-scoped, so a second
worker process would silently reintroduce the write race.
"""

from __future__ import annotations

from fastapi import FastAPI

from api import runtime
from api.errors import register_exception_handlers
from api.routers import (
    advisor,
    contaminant,
    criteria,
    fichas,
    inference,
    patterns,
    recovery,
    vgroove,
)
from api.services.provenance import APP_VERSION

TITLE = "Welding Inspection API"
#: Defined next to the provenance record that prints it; re-exported here.
VERSION = APP_VERSION

DESCRIPTION = (
    "Pre-weld inspection platform: surface/weld YOLO inference, contaminant "
    "detection (Module A), V-groove metrology (Module B), golden patterns, "
    "measurement recovery and PDF fichas. No authentication by design "
    "(local/docker network only)."
)


def create_app() -> FastAPI:
    app = FastAPI(title=TITLE, version=VERSION, description=DESCRIPTION)

    register_exception_handlers(app)

    for module in (inference, contaminant, vgroove, patterns, fichas, recovery, advisor, criteria):
        app.include_router(module.router)

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        """Liveness probe; also reports the enforced single-worker constraint."""
        return {"status": "ok", "workers": runtime.API_WORKERS}

    return app


app = create_app()

__all__ = ["app", "create_app"]
