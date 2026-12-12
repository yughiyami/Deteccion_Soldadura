"""`GET /fichas/{joint_id}.pdf` — the technical ficha as a PDF (Slice 4b).

Spec: `inspection-api` — "Ficha Generation Endpoint"; `welding-inspection` —
"Technical Report Generation".

Slice 3a mounted this path and returned 501 so the URL contract and the
`joint_id` format gate were fixed early. Slice 4b replaces the BODY only: the
path, the parameter, the 422-on-malformed-id and the 404-on-unknown-joint
behaviour are unchanged, and `tests/integration/test_api_fichas.py` asserts all
three still hold.

The handler validates `joint_id` BEFORE it could ever reach a path such as
`data/artifacts/<joint_id>/`, per the ADR "Identifier handling".

An empty measurement history is a 404 rather than an empty document: a ficha is
a record OF an inspection, and issuing a signed-looking report for a joint that
was never inspected is worse than no report.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Response, status

from api.dependencies import get_database, get_settings
from api.schemas.ficha import FichaContext
from api.services import ficha_service
from api.settings import Settings
from api.storage import Database
from api.storage import measurements as measurements_store
from api.storage.ids import validate_id

router = APIRouter(prefix="/fichas", tags=["fichas"])

MEDIA_TYPE = "application/pdf"


def _render(
    joint_id: str,
    context: Optional[FichaContext],
    database: Database,
    settings: Settings,
) -> Response:
    validate_id(joint_id, "joint_id")
    if not measurements_store.list_measurements(database, joint_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="no inspection data for this joint",
        )

    generated = ficha_service.generate_ficha(database, settings, joint_id, context)

    return Response(
        content=generated.pdf_bytes,
        media_type=MEDIA_TYPE,
        headers={
            # `inline` so the operator's browser previews it; the filename is a
            # validated UUID, so the header can never carry injected text.
            "Content-Disposition": f'inline; filename="ficha-{joint_id}.pdf"'
        },
    )


@router.get(
    "/{joint_id}.pdf",
    response_class=Response,
    responses={200: {"content": {MEDIA_TYPE: {}}}},
)
def get_ficha(
    joint_id: str = Path(..., description="Server-issued joint UUID"),
    database: Database = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Render and return the joint's basic PDF ficha (stored measurements only).

    It is stored only while no fuller ficha (POST) exists for the joint.
    """
    return _render(joint_id, None, database, settings)


@router.post(
    "/{joint_id}.pdf",
    response_class=Response,
    responses={200: {"content": {MEDIA_TYPE: {}}}},
)
def post_ficha(
    joint_id: str = Path(..., description="Server-issued joint UUID"),
    context: FichaContext = Body(default_factory=FichaContext),
    database: Database = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Same document as GET, plus the report context the client already holds.

    The context carries the optional ISO 17637 inputs, the viewing conditions, the
    advisor result and the inference responses (with their provenance). Every part
    is optional; whatever is missing prints as "No registrado".
    """
    return _render(joint_id, context, database, settings)


__all__ = ["router"]
