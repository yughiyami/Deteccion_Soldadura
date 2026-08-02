"""`GET /fichas/{joint_id}.pdf` — route reserved by Slice 3a, built in Slice 4b.

Spec: `inspection-api` — "Ficha Generation Endpoint".

Slice 3a mounts the path so the URL contract (and the `joint_id` format gate) is
fixed now. Slice 4b adds `api/services/ficha_service.py` (Jinja template +
WeasyPrint) and replaces the body below with the rendered `application/pdf`
response; the path, the parameter and the 404-on-unknown-joint behaviour do not
change.

The handler validates `joint_id` BEFORE it could ever reach a path such as
`data/artifacts/<joint_id>/`, per the ADR "Identifier handling".
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, status

from api.dependencies import get_database
from api.storage import Database
from api.storage import measurements as measurements_store
from api.storage.ids import validate_id

router = APIRouter(prefix="/fichas", tags=["fichas"])


@router.get("/{joint_id}.pdf", response_class=None)
def get_ficha(
    joint_id: str = Path(..., description="Server-issued joint UUID"),
    database: Database = Depends(get_database),
):
    """Return the joint's PDF ficha (Slice 4b)."""
    validate_id(joint_id, "joint_id")
    if not measurements_store.list_measurements(database, joint_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="no inspection data for this joint",
        )
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="ficha generation lands in Slice 4b (WeasyPrint PDF fichas)",
    )


__all__ = ["router"]
