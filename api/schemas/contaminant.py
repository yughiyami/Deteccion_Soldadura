"""Module A response envelope.

Spec: `inspection-api` — "Module A (Contaminant Detection) Endpoint": verdict,
fired rule(s), measured area percentages, and the cause when NO MEDIBLE.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from modules.contaminant.result import ContaminantResult


class ContaminantResponse(BaseModel):
    joint_id: str
    measurement_id: str
    verdict: str
    #: Module-provided NO MEDIBLE diagnosis, verbatim; NULL otherwise. The
    #: taxonomy is non-exhaustive by spec — never validate it against a closed
    #: list here, the UI displays whatever the module returned.
    cause: Optional[str] = None
    fired_rules: List[str] = Field(default_factory=list)
    global_area_pct: Optional[float] = None
    critical_area_pct: Optional[float] = None

    @classmethod
    def from_result(
        cls, result: ContaminantResult, *, joint_id: str, measurement_id: str
    ) -> "ContaminantResponse":
        return cls(
            joint_id=joint_id,
            measurement_id=measurement_id,
            verdict=result.verdict,
            cause=result.cause,
            fired_rules=list(result.fired_rules),
            global_area_pct=result.global_area_pct,
            critical_area_pct=result.critical_area_pct,
        )


__all__ = ["ContaminantResponse"]
