"""`POST /vgroove` — Module B over HTTP.

Spec: `inspection-api` — "Module B (V-Groove Metrology) Endpoint".

The bounding box is REQUIRED: it is Module B's sole ROI source (automatic coarse
joint detection is out of scope), so a missing box is a request error (422), not
a NO MEDIBLE measurement.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile

from api.dependencies import get_database
from api.schemas.vgroove import VGrooveResponse
from api.services import inspection_service
from api.services.images import decode_upload
from api.storage import Database

router = APIRouter(tags=["vgroove"])


@router.post("/vgroove", response_model=VGrooveResponse)
def inspect_vgroove(
    file: UploadFile = File(...),
    bbox_x: int = Form(..., ge=0, description="Capture-time ROI box, x"),
    bbox_y: int = Form(..., ge=0, description="Capture-time ROI box, y"),
    bbox_w: int = Form(..., gt=0, description="Capture-time ROI box, width"),
    bbox_h: int = Form(..., gt=0, description="Capture-time ROI box, height"),
    joint_id: Optional[str] = Form(None),
    database: Database = Depends(get_database),
) -> VGrooveResponse:
    """Measure a Single-V joint and persist the measurement."""
    inspection = inspection_service.inspect_vgroove(
        database,
        capture=decode_upload(file),
        bbox=(bbox_x, bbox_y, bbox_w, bbox_h),
        joint_id=joint_id,
    )
    return VGrooveResponse.from_result(
        inspection.result,
        joint_id=inspection.joint_id,
        measurement_id=inspection.measurement_id,
    )


__all__ = ["router"]
