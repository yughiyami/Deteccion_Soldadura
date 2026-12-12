"""Acceptance limits exposed to clients so they never duplicate a threshold."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class AcceptanceLimit(BaseModel):
    """One acceptance range. A ``None`` bound is unbounded on that side."""

    minimum: Optional[float] = None
    maximum: Optional[float] = None
    unit: str
    #: ``False`` when the upper bound itself is already a reject (area rules fire
    #: at ``>= threshold``); the angle and gap ranges are inclusive.
    upper_inclusive: bool = True


class VGrooveCriteria(BaseModel):
    angle_deg: AcceptanceLimit
    root_gap_mm: AcceptanceLimit


class ContaminantCriteria(BaseModel):
    global_area_pct: AcceptanceLimit
    critical_area_pct: AcceptanceLimit


class AcceptanceCriteria(BaseModel):
    standard: str
    vgroove: VGrooveCriteria
    contaminant: ContaminantCriteria


__all__ = [
    "AcceptanceCriteria",
    "AcceptanceLimit",
    "ContaminantCriteria",
    "VGrooveCriteria",
]
