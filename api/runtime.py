"""Startup-command constants — the `--workers 1` single source of truth.

Design: ADR "SQLite concurrency". The storage layer serializes writes with a
process-scoped ``threading.Lock``. A second worker PROCESS would hold its own
lock, silently defeating serialization and reintroducing the lost-update race.
The `api` service is therefore a HARD single-worker deployment.

Contract for Slice 4a (docker-compose)
--------------------------------------
``docker/api-entrypoint.sh`` is the ONE place the uvicorn command is written.
The compose `api` service MUST invoke that script::

    services:
      api:
        command: ["/app/docker/api-entrypoint.sh"]

and MUST NOT repeat ``--workers`` inline. This module mirrors the script as
parsed Python constants; ``tests/integration/test_api_workers_guard.py`` asserts
the two never drift and that compose declares no other worker count. Bumping the
worker count anywhere fails that test instead of corrupting the database.

Upgrade path if multi-worker/horizontal scaling is ever needed: migrate the
persistence layer to PostgreSQL (documented in the ADR), not raise this number.
"""

from __future__ import annotations

from typing import Tuple

#: Hard constraint — see the module docstring. Do not raise this.
API_WORKERS = 1

API_APP = "api.main:app"
API_HOST = "0.0.0.0"
API_PORT = 8000

#: Repo-relative path of the executable single source of truth.
ENTRYPOINT_PATH = "docker/api-entrypoint.sh"
ENTRYPOINT_BASENAME = "api-entrypoint.sh"

#: Must stay token-for-token identical to the script's uvicorn line.
UVICORN_COMMAND: Tuple[str, ...] = (
    "uvicorn",
    API_APP,
    "--host",
    API_HOST,
    "--port",
    str(API_PORT),
    "--workers",
    str(API_WORKERS),
)

__all__ = [
    "API_APP",
    "API_HOST",
    "API_PORT",
    "API_WORKERS",
    "ENTRYPOINT_BASENAME",
    "ENTRYPOINT_PATH",
    "UVICORN_COMMAND",
]
