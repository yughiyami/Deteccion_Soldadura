"""Pre-weld advisor request and response envelopes.

The response mirrors `modules.preweld_advisor.result` field for field, so the
module stays the single source of truth; these models only validate and document.

Validation split: the request model checks TYPES and enums (strict, so ``true``
is not a thickness and ``"yes"`` is not a flag). Numeric RANGES are enforced by
the module and surface as a 422 with a Spanish message. They are deliberately
not Pydantic constraints: a failed numeric constraint would echo the rejected
input (possibly ``NaN``) into the error body.
"""

from __future__ import annotations

from typing import List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt

from modules.preweld_advisor import (
    Confidence,
    Load,
    MaterialId,
    Recommendation,
)


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material: MaterialId
    load: Load
    thickness_mm: Union[StrictFloat, StrictInt] = Field(
        description="Thickness of the thickest part, in mm."
    )
    base_metal_temp_c: Optional[Union[StrictFloat, StrictInt]] = Field(
        default=None, description="Base metal temperature in degrees C, if known."
    )
    low_temperature_service: StrictBool = False
    contaminant: Optional[Literal["OXIDO", "ACEITE"]] = Field(
        default=None, description="Verdict vocabulary of the stain colour filter."
    )
    galvanized: StrictBool = False


class OptionItem(BaseModel):
    id: str
    label: str


class AdvisorOptions(BaseModel):
    materials: List[OptionItem]
    loads: List[OptionItem]
    contaminants: List[str]
    thickness_max_mm: float
    base_metal_temp_min_c: float
    base_metal_temp_max_c: float


class SourceOut(BaseModel):
    id: str
    title: str
    url: Optional[str] = None


class MeasureOut(BaseModel):
    unit: str
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    #: A single published value: show it as approximate ("aprox.").
    typical: bool = False
    confidence: Optional[Confidence] = None
    source_ids: List[str] = Field(default_factory=list)
    #: Always present when both bounds are null.
    reason: Optional[str] = None
    note: Optional[str] = None


class AdviceItemOut(BaseModel):
    code: str
    severity: Literal["info", "precaucion", "critico"]
    text: str
    confidence: Confidence
    source_ids: List[str]


class WeldParametersOut(BaseModel):
    diameter_mm: MeasureOut
    amperage_a: MeasureOut
    voltage_v: MeasureOut
    current: Optional[str] = None
    transfer: Optional[str] = None
    shielding_gas: Optional[str] = None
    tabulated_thickness_mm: Optional[float] = None
    notes: List[str] = Field(default_factory=list)


class PreheatAdviceOut(BaseModel):
    status: Literal["requerido", "no_requerido", "ambiente", "sin_dato"]
    minimum_c: MeasureOut
    interpass_max_c: MeasureOut
    category: Optional[Literal["A", "B"]] = None
    band: Optional[str] = None
    application_max_c: Optional[MeasureOut] = None
    application_max_minutes: Optional[MeasureOut] = None
    notes: List[str] = Field(default_factory=list)


class ConsumableOptionOut(BaseModel):
    designation: str
    process: Literal["SMAW", "GMAW"]
    low_hydrogen: bool
    rationale: str
    confidence: Confidence
    source_ids: List[str]
    parameters: WeldParametersOut
    preheat: PreheatAdviceOut


class RecommendationResponse(BaseModel):
    material_id: str
    material_label: str
    load: str
    thickness_mm: float
    base_metal_temp_c: Optional[float] = None
    low_temperature_service: bool
    contaminant: Optional[str] = None
    galvanized: bool
    requires_qualified_wps: bool
    primary: ConsumableOptionOut
    alternatives: List[ConsumableOptionOut]
    warnings: List[AdviceItemOut]
    process_advice: List[AdviceItemOut]
    disclaimer: str
    #: Present whenever the AWS D1.1 preheat table was used.
    edition_caveat: Optional[str] = None
    #: Only the sources actually cited above.
    sources: List[SourceOut]

    @classmethod
    def from_result(cls, result: Recommendation) -> "RecommendationResponse":
        return cls.model_validate(result.to_dict())


__all__ = [
    "AdvisorOptions",
    "OptionItem",
    "RecommendationRequest",
    "RecommendationResponse",
]
