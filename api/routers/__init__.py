"""HTTP routers.

Every handler in this package is a SYNC ``def`` (design ADR "Endpoint style"):
the CV modules and ONNX Runtime are CPU-bound and blocking, so FastAPI's
threadpool is the concurrency model and a coroutine handler here would starve
the event loop. `tests/integration/test_api_contract.py` greps this package and
fails the build if a coroutine handler ever appears.

Handlers parse, delegate to `api.services`, and serialize. Domain errors are
raised, not caught: `api.errors` owns the exception -> status-code mapping.
"""

from __future__ import annotations
