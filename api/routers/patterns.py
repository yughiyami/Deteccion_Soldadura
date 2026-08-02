"""`POST /patterns` and `GET /patterns?material=&lote=`.

Spec: `inspection-api` — "Golden Pattern Management Endpoints", all 3 scenarios.

A reference frame with no ArUco marker raises `PatternCaptureError`, which
`api.errors` maps to HTTP 422 carrying the module's message verbatim — a
pattern-CREATION error, explicitly NOT a NO MEDIBLE outcome and never a 500.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from api.dependencies import get_database, get_settings
from api.schemas.patterns import PatternResponse
from api.services import pattern_service
from api.services.images import decode_upload
from api.settings import Settings
from api.storage import Database

router = APIRouter(prefix="/patterns", tags=["patterns"])


@router.post(
    "", response_model=PatternResponse, status_code=status.HTTP_201_CREATED
)
def create_pattern(
    file: UploadFile = File(..., description="Golden-pattern reference capture"),
    material: str = Form(..., min_length=1),
    lote: str = Form(..., min_length=1),
    roi: Optional[str] = Form(None, description='Inspection ROI as "x,y,w,h"'),
    critical_zone: Optional[str] = Form(
        None, description='Critical sub-zone near the bevel as "x,y,w,h"'
    ),
    database: Database = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> PatternResponse:
    """Capture, sign and persist a golden pattern."""
    record = pattern_service.create_pattern(
        database,
        settings,
        reference_image=decode_upload(file),
        material=material,
        lote=lote,
        roi=pattern_service.parse_rect(roi, "roi"),
        critical_zone=pattern_service.parse_rect(critical_zone, "critical_zone"),
    )
    return PatternResponse.from_record(record)


@router.get("", response_model=List[PatternResponse])
def list_patterns(
    material: Optional[str] = Query(None),
    lote: Optional[str] = Query(None),
    database: Database = Depends(get_database),
) -> List[PatternResponse]:
    """Patterns matching the optional material/lote filters, newest first."""
    return [
        PatternResponse.from_record(record)
        for record in pattern_service.list_patterns(database, material, lote)
    ]


__all__ = ["router"]
