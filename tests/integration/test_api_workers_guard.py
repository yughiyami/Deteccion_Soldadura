"""Config guard: the `api` service MUST start with `--workers 1`.

Spec/design: ADR "SQLite concurrency" — the storage write lock is a
process-scoped `threading.Lock`, so a second worker PROCESS would hold its own
lock and silently reintroduce the lost-update race. Design Testing Strategy,
"config guard" row.

SINGLE SOURCE OF TRUTH (load-bearing for Slice 4a)
--------------------------------------------------
`docker/api-entrypoint.sh` is the ONLY place the uvicorn startup command is
written. `api.runtime` mirrors it as parsed Python constants and this test
asserts the two agree, so:

* Slice 4a's `docker-compose.yml` `api` service MUST use
  `command: ["/app/docker/api-entrypoint.sh"]` (or an equivalent invocation of
  that exact script) and MUST NOT repeat the uvicorn flags inline; and
* any future attempt to bump the worker count — in the script, in the Python
  constant, or by adding an inline `--workers N` to compose — fails here.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest
import yaml

from api import runtime

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINT = REPO_ROOT / runtime.ENTRYPOINT_PATH
COMPOSE = REPO_ROOT / "docker-compose.yml"


def _entrypoint_uvicorn_line() -> str:
    lines = ENTRYPOINT.read_text(encoding="utf-8").splitlines()
    uvicorn_lines = [line.strip() for line in lines if "uvicorn" in line]
    assert len(uvicorn_lines) == 1, (
        "the entrypoint must contain exactly one uvicorn invocation so there is "
        f"one source of truth; found {len(uvicorn_lines)}"
    )
    return uvicorn_lines[0]


def test_entrypoint_script_exists() -> None:
    assert ENTRYPOINT.is_file(), (
        f"{runtime.ENTRYPOINT_PATH} is the single source of truth for the api "
        "startup command and must exist"
    )


def test_entrypoint_command_pins_a_single_worker() -> None:
    assert "--workers 1" in _entrypoint_uvicorn_line()


def test_runtime_constants_declare_one_worker() -> None:
    assert runtime.API_WORKERS == 1
    assert "--workers" in runtime.UVICORN_COMMAND
    flag_index = runtime.UVICORN_COMMAND.index("--workers")
    assert runtime.UVICORN_COMMAND[flag_index + 1] == "1"


def test_python_constant_and_entrypoint_script_do_not_drift() -> None:
    tokens = shlex.split(_entrypoint_uvicorn_line())
    # Drop a leading `exec` so the comparison is against the command itself.
    if tokens and tokens[0] == "exec":
        tokens = tokens[1:]
    assert tuple(tokens) == tuple(runtime.UVICORN_COMMAND), (
        "api/runtime.py and docker/api-entrypoint.sh disagree; they must stay "
        "byte-for-byte equivalent so Slice 4a can reference either one"
    )


def test_no_multi_worker_flag_anywhere_in_compose() -> None:
    """Today there is no `api` service; Slice 4a's must not inline the flag."""
    text = COMPOSE.read_text(encoding="utf-8")
    bad = [m.group(0) for m in re.finditer(r"--workers[= ]\s*(\d+)", text)
           if m.group(1) != "1"]
    assert not bad, f"docker-compose declares a non-single worker count: {bad}"


def test_compose_api_service_delegates_to_the_entrypoint() -> None:
    """Skipped until Slice 4a adds the `api` service; enforced from then on."""
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8")) or {}
    service = (compose.get("services") or {}).get("api")
    if service is None:
        pytest.skip("Slice 4a has not added the `api` service yet")

    command = service.get("command")
    rendered = " ".join(command) if isinstance(command, list) else str(command)
    assert runtime.ENTRYPOINT_BASENAME in rendered, (
        "the api service must invoke docker/api-entrypoint.sh rather than "
        "duplicating the uvicorn flags"
    )
