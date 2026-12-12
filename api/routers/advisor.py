"""`/advisor` — rule-based pre-weld advisory (stateless).

Advisory only: it never replaces a qualified WPS. No persistence and no database
dependency. Invalid input is a 422: Pydantic rejects wrong types and enums, and
the module's `ValueError` (range checks) is mapped by `api.errors`.
"""

from __future__ import annotations

from fastapi import APIRouter

from api.schemas.advisor import (
    AdvisorOptions,
    OptionItem,
    RecommendationRequest,
    RecommendationResponse,
)
from modules import preweld_advisor as advisor

router = APIRouter(prefix="/advisor", tags=["advisor"])


@router.get("/options", response_model=AdvisorOptions)
def advisor_options() -> AdvisorOptions:
    """Materials, loads and input limits the advisor accepts."""
    return AdvisorOptions(
        materials=[
            OptionItem(id=material.id.value, label=material.label)
            for material in advisor.MATERIALS.values()
        ],
        loads=[
            OptionItem(id=load.value, label=label)
            for load, label in advisor.LOAD_LABELS.items()
        ],
        contaminants=list(advisor.CONTAMINANTS),
        thickness_max_mm=advisor.MAX_THICKNESS_MM,
        base_metal_temp_min_c=advisor.MIN_BASE_TEMP_C,
        base_metal_temp_max_c=advisor.MAX_BASE_TEMP_C,
    )


@router.post("/recommendation", response_model=RecommendationResponse)
def advisor_recommendation(request: RecommendationRequest) -> RecommendationResponse:
    """Suggest consumable, parameters, preheat and process advice for one joint."""
    result = advisor.recommend(
        request.material,
        request.load,
        request.thickness_mm,
        base_metal_temp_c=request.base_metal_temp_c,
        low_temperature_service=request.low_temperature_service,
        contaminant=request.contaminant,
        galvanized=request.galvanized,
    )
    return RecommendationResponse.from_result(result)


__all__ = ["router"]
