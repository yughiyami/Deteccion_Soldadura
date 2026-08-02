#!/bin/sh
# Startup command for the `api` service — SINGLE SOURCE OF TRUTH.
#
# `--workers 1` is a HARD constraint, not a tuning knob: the SQLite storage
# layer serializes writes with a process-scoped `threading.Lock`, so a second
# worker process would hold its own lock and silently reintroduce the
# lost-update race (design.md, ADR "SQLite concurrency").
#
# Slice 4a's docker-compose `api` service must run THIS script
# (`command: ["/app/docker/api-entrypoint.sh"]`) rather than duplicating the
# flags. `api/runtime.py` mirrors the command below and
# `tests/integration/test_api_workers_guard.py` fails if the two ever drift.
set -eu

exec uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1
