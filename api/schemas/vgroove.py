"""Module B response envelope.

Spec: `inspection-api` — "Module B (V-Groove Metrology) Endpoint": angle, root
gap, calibration K, verdict, and the cause when NO MEDIBLE.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from modules.vgroove.result import VGrooveResult


class VGrooveResponse(BaseModel):
    joint_id: str
    measurement_id: str
    verdict: str
    #: Module-provided NO MEDIBLE diagnosis, verbatim; NULL otherwise.
    cause: Optional[str] = None
    fired_rules: List[str] = Field(default_factory=list)
    angle_deg: Optional[float] = None
    root_gap_mm: Optional[float] = None
    #: Calibration scale in px/mm. Present even for some NO MEDIBLE causes,
    #: because it is a property of the capture, not of the measurement.
    K_px_mm: Optional[float] = None

    @classmethod
    def from_result(
        cls, result: VGrooveResult, *, joint_id: str, measurement_id: str
    ) -> "VGrooveResponse":
        return cls(
            joint_id=joint_id,
            measurement_id=measurement_id,
            verdict=result.verdict,
            cause=result.cause,
            fired_rules=list(result.fired_rules),
            angle_deg=result.angle_deg,
            root_gap_mm=result.root_gap_mm,
            K_px_mm=result.K_px_mm,
        )


__all__ = ["VGrooveResponse"]
