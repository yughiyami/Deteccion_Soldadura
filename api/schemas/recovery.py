"""Measurement-recovery request/response envelopes.

Spec: `measurement-recovery` — "Recapture Attempt Limit", "Manual Inspector
Entry", "Provenance Tracking".
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field

from api.schemas.contaminant import ContaminantResponse
from api.schemas.vgroove import VGrooveResponse
from api.storage.measurements import MeasurementRecord


class RecaptureAttemptResponse(BaseModel):
    """State after one guided recapture attempt.

    ``measurement`` is populated only when the re-run produced a measurement; a
    NO MEDIBLE re-run instead bumps ``attempts`` and stores ``last_cause``.
    """

    measurement_id: str
    attempts: int
    unlocked_manual: bool
    #: Verbatim module cause of the LAST failure; never validated against a
    #: closed list (the taxonomy is non-exhaustive by spec).
    last_cause: Optional[str] = None
    verdict: str
    measurement: Optional[Union[VGrooveResponse, ContaminantResponse]] = None


class ManualEntryRequest(BaseModel):
    """Inspector-entered values, keyed exactly like the module result fields."""

    value: Dict[str, Any]


class ManualEntryResponse(BaseModel):
    measurement_id: str
    joint_id: str
    kind: str
    provenance: str
    verdict: str
    fired_rules: List[str] = Field(default_factory=list)
    value: Dict[str, Any] = Field(default_factory=dict)
    created_at: str

    @classmethod
    def from_record(cls, record: MeasurementRecord) -> "ManualEntryResponse":
        return cls(
            measurement_id=record.id,
            joint_id=record.joint_id,
            kind=record.kind,
            provenance=record.provenance,
            verdict=record.verdict,
            fired_rules=list(record.fired_rules),
            value=dict(record.value),
            created_at=record.created_at,
        )


__all__ = [
    "ManualEntryRequest",
    "ManualEntryResponse",
    "RecaptureAttemptResponse",
]
