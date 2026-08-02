"""Module A result contract and the NO MEDIBLE cause vocabulary.

Design reference: `Interfaces / Contracts` and `Module A Pipeline` step 10.

The :class:`ContaminantResult` field set is load-bearing downstream:

* Slice 2 persists ``verdict``, ``fired_rules`` and ``cause`` into
  `measurements` (`cause` is nullable and holds the NO MEDIBLE diagnosis).
* Slice 3a serialises the same fields as the `POST /contaminant` response.
* Slice 4a renders ``cause`` verbatim in the guided-recapture UI.

Do not rename, reorder or drop fields.

NO MEDIBLE and RECHAZADO are NEVER conflated: a NO MEDIBLE result always
carries a ``cause`` and an empty ``fired_rules``; a RECHAZADO result always
carries at least one fired rule and a ``None`` cause.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


class Verdict:
    """Verdict vocabulary shared with Module B and the ficha templates."""

    APROBADO = "APROBADO"
    RECHAZADO = "RECHAZADO"
    NO_MEDIBLE = "NO MEDIBLE"


#: The four NO MEDIBLE causes of Module A's decision tree. These exact strings
#: are surfaced to the operator and stored in `measurements.cause`.
CAUSE_PATTERN_NOT_SELECTED = "pattern not selected"
CAUSE_MARKER_NOT_FOUND_IN_CAPTURE = "reference marker not found in capture"
CAUSE_ALIGNMENT_TOLERANCE_EXCEEDED = "alignment error exceeds tolerance"
CAUSE_INSUFFICIENT_VALID_AREA = (
    "specular area exceeds threshold (insufficient valid area)"
)

NO_MEDIBLE_CAUSES = (
    CAUSE_PATTERN_NOT_SELECTED,
    CAUSE_MARKER_NOT_FOUND_IN_CAPTURE,
    CAUSE_ALIGNMENT_TOLERANCE_EXCEEDED,
    CAUSE_INSUFFICIENT_VALID_AREA,
)


@dataclass(frozen=True)
class ContaminantResult:
    """Outcome of a Module A inspection (pure value object, no I/O)."""

    verdict: str
    cause: Optional[str] = None
    fired_rules: List[str] = field(default_factory=list)
    global_area_pct: Optional[float] = None
    critical_area_pct: Optional[float] = None


def no_medible(cause: str) -> ContaminantResult:
    """Build a NO MEDIBLE result: no rules fired, no percentages computed."""
    if cause not in NO_MEDIBLE_CAUSES:
        raise ValueError(f"unknown NO MEDIBLE cause: {cause!r}")
    return ContaminantResult(verdict=Verdict.NO_MEDIBLE, cause=cause)
