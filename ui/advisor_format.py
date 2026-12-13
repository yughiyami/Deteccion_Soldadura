"""Formatting and decisions of the pre-weld advisor panel (pure)."""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from ui.gauges import fmt_limit

NO_DATA = "Sin dato disponible; consulte la ficha del fabricante"

CONFIDENCE_LABELS = {
    "verificado": "Verificado",
    "secundario": "Secundario",
    "practica_general": "Práctica general",
}
#: Text markers so confidence is readable without colour (filled = stronger).
CONFIDENCE_MARKERS = {"verificado": "●●●", "secundario": "●●○", "practica_general": "●○○"}

SEVERITY_LABELS = {"critico": "Crítico", "precaucion": "Precaución", "info": "Información"}
SEVERITY_ORDER = {"critico": 0, "precaucion": 1, "info": 2}
SEVERITY_TONE = {"critico": "fail", "precaucion": "warn", "info": "neutral"}

PREHEAT_LABELS = {
    "requerido": "Requerido",
    "no_requerido": "No requerido",
    "ambiente": "Temperatura ambiente",
    "sin_dato": "Sin dato",
}

PROCESS_LABELS = {"SMAW": "SMAW (electrodo revestido)", "GMAW": "GMAW (MIG/MAG)"}

#: Request fields that make a recommendation specific to its inputs.
INPUT_FIELDS = (
    "material", "load", "thickness_mm", "base_metal_temp_c",
    "low_temperature_service", "contaminant", "galvanized",
)


#: A real option value for "no contaminant": `None` would render Streamlit's English placeholder.
NO_CONTAMINANT = "NINGUNO"

_WIDGET_KEYS = (
    "adv_material", "adv_load", "adv_thickness", "adv_temp_unknown", "adv_temp",
    "adv_lowtemp", "adv_galvanized", "adv_contaminant",
)


def request_from_widgets(widgets: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """The advisor request that the saved widget values describe, or ``None``
    when they are incomplete (the panel was never rendered)."""
    if any(key not in widgets for key in _WIDGET_KEYS):
        return None
    contaminant = widgets["adv_contaminant"]
    return {
        "material": widgets["adv_material"],
        "load": widgets["adv_load"],
        "thickness_mm": float(widgets["adv_thickness"]),
        "base_metal_temp_c": None if widgets["adv_temp_unknown"] else float(widgets["adv_temp"]),
        "low_temperature_service": bool(widgets["adv_lowtemp"]),
        "contaminant": None if contaminant == NO_CONTAMINANT else contaminant,
        "galvanized": bool(widgets["adv_galvanized"]),
    }


def _bound(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _unit_suffix(unit: str) -> str:
    return f" {unit}" if unit else ""


def is_missing(measure: Optional[Mapping[str, Any]]) -> bool:
    if not measure:
        return True
    return _bound(measure.get("minimum")) is None and _bound(measure.get("maximum")) is None


def format_measure(measure: Optional[Mapping[str, Any]]) -> str:
    """A measure as text. Null values give their reason, never 0 or blank."""
    if is_missing(measure):
        reason = (measure or {}).get("reason")
        return str(reason) if reason else NO_DATA
    low, high = _bound(measure.get("minimum")), _bound(measure.get("maximum"))
    unit = _unit_suffix(str(measure.get("unit") or ""))
    if measure.get("typical"):
        return f"aprox. {fmt_limit(low if low is not None else high)}{unit}"
    if low is not None and high is not None:
        if low == high:
            return f"{fmt_limit(low)}{unit}"
        return f"{fmt_limit(low)} – {fmt_limit(high)}{unit}"
    if low is not None:
        return f"≥ {fmt_limit(low)}{unit}"
    return f"≤ {fmt_limit(high)}{unit}"


def confidence_label(confidence: Optional[str]) -> str:
    return CONFIDENCE_LABELS.get(confidence or "", "Sin dato")


def confidence_marker(confidence: Optional[str]) -> str:
    return CONFIDENCE_MARKERS.get(confidence or "", "○○○")


def severity_label(severity: str) -> str:
    return SEVERITY_LABELS.get(severity, severity)


def sort_by_severity(items: Iterable[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    return sorted(items, key=lambda item: SEVERITY_ORDER.get(item.get("severity", ""), 99))


def ficha_update(result: Mapping[str, Any]) -> Dict[str, str]:
    """The traceability fields the advisor may fill.

    Deliberately NOT voltage or current: those are values measured at the
    welding machine, not recommended ones.
    """
    primary = result.get("primary") or {}
    thickness = result.get("thickness_mm")
    thickness_text = f" / {fmt_limit(float(thickness))} mm" if thickness is not None else ""
    return {
        "material_base": f"{result.get('material_label', '')}{thickness_text}",
        "consumible": str(primary.get("designation", "")),
        "proceso": str(primary.get("process", "")),
    }


def is_stale(current: Mapping[str, Any], used: Optional[Mapping[str, Any]]) -> bool:
    """True when the inputs on screen differ from those of the shown result."""
    if used is None:
        return False
    return any(current.get(field) != used.get(field) for field in INPUT_FIELDS)


def current_result(advisor: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
    """The saved recommendation, or ``None`` when absent or stale.

    The panel hides a stale result, so nothing else may use it either: the PDF
    and the electrical precaution both read the result through here.
    """
    result = advisor.get("result")
    if not result:
        return None
    current = request_from_widgets(advisor.get("inputs") or {})
    if current is not None and is_stale(current, advisor.get("inputs_used")):
        return None
    return result


def cited(sources: Sequence[Mapping[str, Any]], ids: Iterable[str]) -> List[Mapping[str, Any]]:
    """Sources for `ids`, in citation order, without repeats or unknown ids."""
    by_id = {source["id"]: source for source in sources}
    seen: List[str] = []
    for source_id in ids:
        if source_id in by_id and source_id not in seen:
            seen.append(source_id)
    return [by_id[source_id] for source_id in seen]


def safe_url(url: Optional[str]) -> Optional[str]:
    if url and url.lower().startswith(("https://", "http://")):
        return url
    return None


__all__ = [
    "INPUT_FIELDS",
    "NO_CONTAMINANT",
    "NO_DATA",
    "PREHEAT_LABELS",
    "PROCESS_LABELS",
    "SEVERITY_TONE",
    "cited",
    "confidence_label",
    "confidence_marker",
    "ficha_update",
    "format_measure",
    "is_missing",
    "is_stale",
    "request_from_widgets",
    "safe_url",
    "severity_label",
    "sort_by_severity",
]
