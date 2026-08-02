"""`POST /recovery/{measurement_id}/attempt` and `.../manual`.

Spec: `measurement-recovery` — "Recapture Attempt Limit", "Manual Inspector
Entry"; exposed per `inspection-api`.

Status mapping is delegated: `ManualEntryLockedError` and
`MeasurementNotFoundError` carry their own `http_status` (409 / 404) and
`api.errors` turns them into responses, so the policy lives in exactly one place
(the Slice 2 state machine) and is not re-derived here.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile, status

from api.dependencies import get_database, get_settings
from api.schemas.contaminant import ContaminantResponse
from api.schemas.recovery import (
    ManualEntryRequest,
    ManualEntryResponse,
    RecaptureAttemptResponse,
)
from api.schemas.vgroove import VGrooveResponse
from api.services import recovery_service
from api.services.images import decode_upload
from api.settings import Settings
from api.storage import Database
from modules.contaminant.result import ContaminantResult

router = APIRouter(prefix="/recovery", tags=["recovery"])


def _serialize(inspection) -> Optional[object]:
    if inspection is None:
        return None
    schema = (
        ContaminantResponse
        if isinstance(inspection.result, ContaminantResult)
        else VGrooveResponse
    )
    return schema.from_result(
        inspection.result,
        joint_id=inspection.joint_id,
        measurement_id=inspection.measurement_id,
    )


@router.post("/{measurement_id}/attempt", response_model=RecaptureAttemptResponse)
def record_attempt(
    measurement_id: str = Path(...),
    file: UploadFile = File(..., description="The recaptured image"),
    pattern_id: Optional[str] = Form(None, description="Required for Module A"),
    bbox_x: Optional[int] = Form(None),
    bbox_y: Optional[int] = Form(None),
    bbox_w: Optional[int] = Form(None),
    bbox_h: Optional[int] = Form(None),
    database: Database = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> RecaptureAttemptResponse:
    """Re-run the module behind a NO MEDIBLE measurement with a fresh capture."""
    box = (bbox_x, bbox_y, bbox_w, bbox_h)
    outcome = recovery_service.record_attempt(
        database,
        settings,
        measurement_id,
        capture=decode_upload(file),
        pattern_id=pattern_id,
        bbox=None if None in box else box,
    )
    return RecaptureAttemptResponse(
        measurement_id=measurement_id,
        attempts=outcome.state.attempts,
        unlocked_manual=outcome.state.unlocked_manual,
        last_cause=outcome.state.last_cause,
        verdict=outcome.verdict,
        measurement=_serialize(outcome.inspection),
    )


@router.post(
    "/{measurement_id}/manual",
    response_model=ManualEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_manual_entry(
    payload: ManualEntryRequest,
    measurement_id: str = Path(...),
    database: Database = Depends(get_database),
) -> ManualEntryResponse:
    """Record an inspector's value once the recapture attempts are exhausted.

    409 while attempts remain, 404 for an unknown measurement; on success the
    SAME AWS D1.1 acceptance rules are applied and the row is tagged
    `provenance='manual'`.
    """
    record = recovery_service.submit_manual_entry(
        database, measurement_id, payload.value
    )
    return ManualEntryResponse.from_record(record)


__all__ = ["router"]
