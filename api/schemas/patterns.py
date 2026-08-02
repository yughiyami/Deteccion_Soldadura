"""Golden-pattern response envelope.

Spec: `inspection-api` — "Golden Pattern Management Endpoints".
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from pydantic import BaseModel

from api.storage.patterns import PatternRecord

#: (x, y, w, h) in the reference frame.
Rect = Tuple[int, int, int, int]


class PatternResponse(BaseModel):
    id: str
    material: str
    lote: str
    capture_date: str
    recal_policy: Optional[str] = None
    recal_date: Optional[str] = None

    @classmethod
    def from_record(cls, record: PatternRecord) -> "PatternResponse":
        return cls(
            id=record.id,
            material=record.material,
            lote=record.lote,
            capture_date=record.capture_date,
            recal_policy=record.recal_policy,
            recal_date=record.recal_date,
        )


PatternListResponse = List[PatternResponse]

__all__ = ["PatternListResponse", "PatternResponse", "Rect"]
