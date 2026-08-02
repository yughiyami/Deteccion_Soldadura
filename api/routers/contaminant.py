"""`POST /contaminant?pattern_id=` — Module A over HTTP.

Spec: `inspection-api` — "Module A (Contaminant Detection) Endpoint".
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from api.dependencies import get_database, get_settings
from api.schemas.contaminant import ContaminantResponse
from api.services import inspection_service
from api.services.images import decode_upload
from api.settings import Settings
from api.storage import Database

router = APIRouter(tags=["contaminant"])


@router.post("/contaminant", response_model=ContaminantResponse)
def inspect_contaminant(
    pattern_id: str = Query(..., description="Server-issued golden-pattern UUID"),
    file: UploadFile = File(...),
    joint_id: Optional[str] = Form(
        None, description="Echo a previously issued joint id to group measurements"
    ),
    database: Database = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> ContaminantResponse:
    """Inspect a capture against a golden pattern and persist the measurement.

    NO MEDIBLE is a 200 with a `cause`, not an error: the capture reached the
    module and the module returned a verdict.
    """
    inspection = inspection_service.inspect_contaminant(
        database,
        settings,
        capture=decode_upload(file),
        pattern_id=pattern_id,
        joint_id=joint_id,
    )
    return ContaminantResponse.from_result(
        inspection.result,
        joint_id=inspection.joint_id,
        measurement_id=inspection.measurement_id,
    )


__all__ = ["router"]
