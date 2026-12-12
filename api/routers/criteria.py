"""`GET /acceptance-criteria` — the limits Module A and B evaluate against.

Stateless and read-only. Values come straight from the module constants, so a
retuned threshold reaches the UI without a client change.
"""

from __future__ import annotations

from fastapi import APIRouter

from api.schemas.criteria import (
    AcceptanceCriteria,
    AcceptanceLimit,
    ContaminantCriteria,
    VGrooveCriteria,
)
from modules.contaminant import rules as contaminant_rules
from modules.vgroove import rules as vgroove_rules

router = APIRouter(tags=["criteria"])

STANDARD = "AWS D1.1"


@router.get("/acceptance-criteria", response_model=AcceptanceCriteria)
def acceptance_criteria() -> AcceptanceCriteria:
    """Acceptance ranges for bevel angle, root gap and contaminated area."""
    return AcceptanceCriteria(
        standard=STANDARD,
        vgroove=VGrooveCriteria(
            angle_deg=AcceptanceLimit(
                minimum=vgroove_rules.ANGLE_MIN_DEG,
                maximum=vgroove_rules.ANGLE_MAX_DEG,
                unit="°",
            ),
            root_gap_mm=AcceptanceLimit(
                minimum=vgroove_rules.GAP_MIN_MM,
                maximum=vgroove_rules.GAP_MAX_MM,
                unit="mm",
            ),
        ),
        contaminant=ContaminantCriteria(
            global_area_pct=AcceptanceLimit(
                maximum=contaminant_rules.GLOBAL_AREA_THRESHOLD_PCT,
                unit="%",
                upper_inclusive=False,
            ),
            critical_area_pct=AcceptanceLimit(
                maximum=contaminant_rules.CRITICAL_AREA_THRESHOLD_PCT,
                unit="%",
                upper_inclusive=False,
            ),
        ),
    )


__all__ = ["router"]
