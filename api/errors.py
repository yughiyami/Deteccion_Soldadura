"""Domain exception -> HTTP status mapping, registered once on the app.

Routers raise; they never translate. Two of the Slice 2 exceptions already carry
the answer (`ManualEntryLockedError.http_status == 409`,
`MeasurementNotFoundError.http_status == 404`), so those are honoured rather than
re-derived — there is exactly one place that decides recovery policy.

`InvalidIdentifierError` becomes a 422 and its message NEVER echoes the rejected
value: it is untrusted input and must not be reflected into a response.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.services.ficha_service import PdfEngineUnavailableError
from api.services.images import InvalidImageError
from api.services.inference_service import ModelNotAvailableError, UnknownModelError
from api.services.pattern_service import (
    PatternAssetsMissingError,
    PatternNotFoundError,
)
from api.services.recovery_service import MissingRecaptureInputError
from api.storage.ids import InvalidIdentifierError
from api.storage.measurements import UnsupportedResultError
from api.storage.recovery import ManualEntryLockedError, MeasurementNotFoundError
from modules.contaminant import PatternCaptureError
from modules.vgroove import UnsupportedBevelTypeError

#: Exceptions whose status code is fixed here (they carry no `http_status`).
_STATUS_BY_TYPE = {
    PatternCaptureError: 422,
    InvalidIdentifierError: 422,
    UnsupportedBevelTypeError: 422,
    UnsupportedResultError: 422,
    ValueError: 422,
}

#: Exceptions that declare their own status code (Slice 2 and the services).
_SELF_DESCRIBING = (
    ManualEntryLockedError,
    MeasurementNotFoundError,
    InvalidImageError,
    MissingRecaptureInputError,
    PatternNotFoundError,
    PatternAssetsMissingError,
    UnknownModelError,
    # 503: the configured backend has no weights on disk. Deliberately an
    # error and not a silent switch to the other engine (task 3b.4).
    ModelNotAvailableError,
    # 503: WeasyPrint's native Pango/Cairo/GDK libraries are missing from THIS
    # deployment (Slice 4b). The request and the template are fine, the image is
    # not — so it is an availability fault, never a 500 and never a silent
    # "here is your empty PDF".
    PdfEngineUnavailableError,
)


def _json(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail})


def register_exception_handlers(app: FastAPI) -> None:
    for exception_type in _SELF_DESCRIBING:

        def handler(_: Request, exc: Exception) -> JSONResponse:
            return _json(getattr(exc, "http_status", 400), str(exc))

        app.add_exception_handler(exception_type, handler)

    for exception_type, status_code in _STATUS_BY_TYPE.items():

        def fixed_handler(
            _: Request, exc: Exception, status_code: int = status_code
        ) -> JSONResponse:
            return _json(status_code, str(exc))

        app.add_exception_handler(exception_type, fixed_handler)


__all__ = ["register_exception_handlers"]
