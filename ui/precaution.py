"""Recorded welding current/voltage versus the advisor's recommended range.

A notice is a PRECAUTION for the inspector to weigh, not a verdict: the advisor
is advisory and the qualified WPS prevails. No notice when the value is
unrecorded (0, negative, empty, NaN), when the range is unknown, or when the
advisor only gave a single typical value (a point is not a range).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Mapping, Optional

from ui.gauges import fmt_limit

_QUANTITIES = (
    ("amperaje", "amperage_a", "Corriente"),
    ("voltaje", "voltage_v", "Voltaje"),
)


@dataclass(frozen=True)
class Notice:
    quantity: str  # fichas_config key: "amperaje" or "voltaje"
    direction: str  # "below" | "above"
    recorded: float
    minimum: Optional[float]
    maximum: Optional[float]
    unit: str
    text: str


def _recorded(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) and number > 0 else None


def _bound(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _range_text(minimum: Optional[float], maximum: Optional[float], unit: str) -> str:
    if minimum is not None and maximum is not None:
        return f"{fmt_limit(minimum)} – {fmt_limit(maximum)} {unit}"
    if maximum is not None:
        return f"hasta {fmt_limit(maximum)} {unit}"
    return f"desde {fmt_limit(minimum or 0.0)} {unit}"


def electrical_notices(
    recommendation: Optional[Mapping[str, Any]], amperage: Any, voltage: Any
) -> List[Notice]:
    primary = (recommendation or {}).get("primary") if isinstance(recommendation, Mapping) else None
    parameters = (primary or {}).get("parameters") if isinstance(primary, Mapping) else None
    if not isinstance(parameters, Mapping):
        return []

    context = (
        f"{primary.get('designation', 'consumible')} · "
        f"{recommendation.get('material_label', '')} · {fmt_limit(float(recommendation.get('thickness_mm') or 0))} mm"
    )
    notices: List[Notice] = []
    for quantity, field, label in _QUANTITIES:
        recorded = _recorded(amperage if quantity == "amperaje" else voltage)
        measure = parameters.get(field)
        if recorded is None or not isinstance(measure, Mapping) or measure.get("typical"):
            continue
        minimum, maximum = _bound(measure.get("minimum")), _bound(measure.get("maximum"))
        if minimum is None and maximum is None:
            continue
        unit = str(measure.get("unit") or "")
        if minimum is not None and recorded < minimum:
            direction = "below"
        elif maximum is not None and recorded > maximum:
            direction = "above"
        else:
            continue
        side = "por debajo" if direction == "below" else "por encima"
        notices.append(
            Notice(
                quantity=quantity,
                direction=direction,
                recorded=recorded,
                minimum=minimum,
                maximum=maximum,
                unit=unit,
                text=(
                    f"Precaución: {label.lower()} registrada de {fmt_limit(recorded)} {unit}, "
                    f"{side} del rango recomendado de {_range_text(minimum, maximum, unit)} "
                    f"({context}). Contraste con el WPS calificado."
                ),
            )
        )
    return notices


__all__ = ["Notice", "electrical_notices"]
