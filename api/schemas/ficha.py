"""Report context a client may attach to a ficha request.

The PDF builder stays server-side. The UI sends the data it already holds (the
optional ISO 17637 inputs, the viewing conditions, the advisor result and the
inference responses it received) and the server turns it into the document.

Everything here is OPTIONAL. An empty body is a valid context, so the original
`GET /fichas/{joint_id}.pdf` flow keeps working and simply prints "No registrado"
where nothing was recorded. Blank strings count as "not entered".
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from api.schemas.advisor import RecommendationResponse
from api.schemas.inference import InferenceResponse

#: A model run per model at most (surface, weld); a little slack for clients
#: that resend a run, but never an unbounded list.
MAX_INFERENCES = 4

SHORT = 300
LONG = 4000


def _blank_to_none(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


class InspectionData(BaseModel):
    """ISO 17637 clause 7 inputs the inspector may add (all optional)."""

    component_manufacturer: Optional[str] = Field(default=None, max_length=SHORT)
    testing_body: Optional[str] = Field(default=None, max_length=SHORT)
    component_id: Optional[str] = Field(default=None, max_length=SHORT)
    joint_number: Optional[str] = Field(default=None, max_length=SHORT)
    project_order: Optional[str] = Field(default=None, max_length=SHORT)
    base_material: Optional[str] = Field(default=None, max_length=SHORT)
    thickness_mm: Optional[float] = Field(default=None, gt=0, le=1000)
    joint_type: Optional[str] = Field(default=None, max_length=SHORT)
    welding_process: Optional[str] = Field(default=None, max_length=SHORT)
    acceptance_standard: Optional[str] = Field(default=None, max_length=SHORT)
    quality_level: Optional[str] = Field(default=None, max_length=SHORT)
    imperfection_location: Optional[str] = Field(default=None, max_length=LONG)
    extent_of_testing: Optional[str] = Field(default=None, max_length=LONG)
    test_devices: Optional[str] = Field(default=None, max_length=LONG)
    inspector_name: Optional[str] = Field(default=None, max_length=SHORT)
    inspection_date: Optional[str] = Field(default=None, max_length=40)
    inspector_verdict: Optional[str] = Field(default=None, max_length=SHORT)
    inspector_observations: Optional[str] = Field(default=None, max_length=LONG)

    _strip = field_validator("*", mode="before")(_blank_to_none)


class CaptureConditions(BaseModel):
    """Viewing conditions measured by the operator (ISO 17637 clause 4)."""

    illuminance_lx: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    viewing_distance_mm: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    viewing_angle_deg: Optional[float] = Field(default=None, ge=0, le=180)


class FichaContext(BaseModel):
    inspection: InspectionData = Field(default_factory=InspectionData)
    capture_conditions: CaptureConditions = Field(default_factory=CaptureConditions)
    #: The advisor recommendation exactly as `POST /advisor/recommendation` returned it.
    advisor: Optional[RecommendationResponse] = None
    #: Inference responses (weld and/or surface) exactly as the API returned them.
    inferences: List[InferenceResponse] = Field(default_factory=list, max_length=MAX_INFERENCES)


__all__ = [
    "MAX_INFERENCES",
    "CaptureConditions",
    "FichaContext",
    "InspectionData",
]
