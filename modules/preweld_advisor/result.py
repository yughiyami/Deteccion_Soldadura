"""Result contract of the pre-weld advisor.

Design rule: a number never travels alone. :class:`Measure` carries its unit,
confidence and sources, and a measure with no value MUST carry the reason.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from typing import Any, Dict, Optional, Tuple

from .sources import Confidence, Source

#: Standard reason for every datum the research document does not provide.
NO_DATA_REASON = "sin dato verificado; usar la ficha del fabricante"

DISCLAIMER = (
    "Recomendación orientativa basada en reglas; no sustituye un WPS calificado "
    "ni la ficha técnica del consumible. Ante cualquier diferencia prevalece la "
    "ficha del fabricante, y la decisión final corresponde a un ingeniero o "
    "inspector de soldadura calificado."
)

D1_1_EDITION_CAVEAT = (
    "Los valores de precalentamiento de AWS D1.1 provienen de un manual del "
    "Ejército de EE. UU. (UFC 3-320-01A) que reproduce una edición de "
    "aproximadamente 1996-2000. Un ingeniero de soldadura debe contrastarlos con "
    "la edición contractual antes de usarlos en producción."
)


class Severity:
    INFO = "info"
    PRECAUCION = "precaucion"
    CRITICO = "critico"


@dataclass(frozen=True)
class Measure:
    """A sourced number or range, or an explained absence.

    ``typical`` marks a single published value (``minimum == maximum``) that the
    UI should present as approximate. A one-sided limit leaves the other bound
    ``None`` (for example a maximum interpass temperature).
    """

    unit: str
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    typical: bool = False
    confidence: Optional[Confidence] = None
    source_ids: Tuple[str, ...] = ()
    reason: Optional[str] = None
    note: Optional[str] = None

    def __post_init__(self) -> None:
        bounds = [b for b in (self.minimum, self.maximum) if b is not None]
        if not bounds:
            if not (self.reason and self.reason.strip()):
                raise ValueError("a Measure without a value must state its reason")
            if self.typical:
                raise ValueError("a Measure without a value cannot be typical")
            return
        if not all(math.isfinite(b) for b in bounds):
            raise ValueError("Measure bounds must be finite")
        if self.confidence is None or not self.source_ids:
            raise ValueError("a Measure with a value needs confidence and sources")
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.minimum > self.maximum
        ):
            raise ValueError("Measure minimum exceeds maximum")
        if self.typical and (self.minimum is None or self.minimum != self.maximum):
            raise ValueError("a typical Measure is a single value (minimum == maximum)")

    @classmethod
    def unavailable(
        cls,
        unit: str,
        reason: str = NO_DATA_REASON,
        *,
        confidence: Optional[Confidence] = None,
        source_ids: Tuple[str, ...] = (),
        note: Optional[str] = None,
    ) -> "Measure":
        return cls(
            unit=unit,
            reason=reason,
            confidence=confidence,
            source_ids=source_ids,
            note=note,
        )


@dataclass(frozen=True)
class AdviceItem:
    code: str
    severity: str
    text: str
    confidence: Confidence
    source_ids: Tuple[str, ...]


@dataclass(frozen=True)
class WeldParameters:
    diameter_mm: Measure
    amperage_a: Measure
    voltage_v: Measure
    current: Optional[str] = None
    transfer: Optional[str] = None
    shielding_gas: Optional[str] = None
    #: Aluminium GMAW only: the Hobart table row actually used.
    tabulated_thickness_mm: Optional[float] = None
    notes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class PreheatAdvice:
    #: "requerido" | "no_requerido" | "ambiente" | "sin_dato"
    status: str
    minimum_c: Measure
    interpass_max_c: Measure
    #: D1.1 category ("A" / "B") when the carbon-steel table was used.
    category: Optional[str] = None
    #: Thickness band id of the table row used ("<=19", ">19 to 38", ...).
    band: Optional[str] = None
    #: Aluminium: ceiling and duration if preheat is applied anyway.
    application_max_c: Optional[Measure] = None
    application_max_minutes: Optional[Measure] = None
    notes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ConsumableOption:
    designation: str
    process: str  # "SMAW" | "GMAW"
    low_hydrogen: bool
    rationale: str
    confidence: Confidence
    source_ids: Tuple[str, ...]
    parameters: WeldParameters
    preheat: PreheatAdvice


@dataclass(frozen=True)
class Recommendation:
    material_id: str
    material_label: str
    load: str
    thickness_mm: float
    base_metal_temp_c: Optional[float]
    low_temperature_service: bool
    contaminant: Optional[str]
    galvanized: bool
    requires_qualified_wps: bool
    primary: ConsumableOption
    alternatives: Tuple[ConsumableOption, ...]
    warnings: Tuple[AdviceItem, ...]
    process_advice: Tuple[AdviceItem, ...]
    disclaimer: str
    edition_caveat: Optional[str]
    sources: Tuple[Source, ...]

    def to_dict(self) -> Dict[str, Any]:
        return _plain(self)


def _plain(value: Any) -> Any:
    """JSON-ready copy: dataclasses -> dicts, tuples -> lists, enums -> values."""
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    return value


__all__ = [
    "D1_1_EDITION_CAVEAT",
    "DISCLAIMER",
    "NO_DATA_REASON",
    "AdviceItem",
    "ConsumableOption",
    "Measure",
    "PreheatAdvice",
    "Recommendation",
    "Severity",
    "WeldParameters",
]
