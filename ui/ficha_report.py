"""What the UI sends to the server-side ficha builder (pure: no Streamlit, no I/O).

The PDF is built by the API. This module only collects what the session already
holds and gives it the wire names `POST /fichas/{joint_id}.pdf` expects:

* the optional ISO 17637 inputs and, once confirmed, the inspector's dictamen;
* the viewing conditions;
* the pre-weld advisor result, when it still matches the inputs on screen;
* the inference responses of the weld and surface models (their provenance and
  stain colour verdicts travel inside them). Image bytes never travel.

Empty values and "not specified" placeholders are omitted, so the server prints
"No registrado" instead of a choice the operator never made.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from ui import advisor_format as fmt
from ui import dictamen

#: manual_data key -> `inspection` field of the wire model.
_INSPECTION_FIELDS = {
    "fabricante_componente": "component_manufacturer",
    "organismo_ensayo": "testing_body",
    "componente": "component_id",
    "num_junta": "joint_number",
    "proyecto_ot": "project_order",
    "material_base": "base_material",
    "espesor_mm": "thickness_mm",
    "tipo_junta": "joint_type",
    "proceso": "welding_process",
    "norma": "acceptance_standard",
    "nivel_calidad": "quality_level",
    "ubicacion_imperfecciones": "imperfection_location",
    "alcance_ensayo": "extent_of_testing",
    "equipos_ensayo": "test_devices",
    "inspector_nombre": "inspector_name",
    "fecha_ensayo": "inspection_date",
}

_DICTAMEN_FIELDS = {
    "veredicto_final": "inspector_verdict",
    "observaciones": "inspector_observations",
}

_CAPTURE_FIELDS = {
    "iluminancia_lx": "illuminance_lx",
    "distancia_observacion_mm": "viewing_distance_mm",
    "angulo_observacion_deg": "viewing_angle_deg",
}

_NUMERIC = {"espesor_mm"}

#: Text limits of `api/schemas/ficha.py` (SHORT, LONG and the date field). A longer
#: value is a 422 on the whole PDF request, so the widgets stop typing at the limit.
SHORT_MAX_CHARS = 300
LONG_MAX_CHARS = 4000
_LONG_FIELDS = {"ubicacion_imperfecciones", "alcance_ensayo", "equipos_ensayo", "observaciones"}
_DATE_MAX_CHARS = {"fecha_ensayo": 40}
_PLACEHOLDERS = {"no especificada", "no especificado"}


def max_chars(key: str) -> Optional[int]:
    """Longest text the server accepts for ``key``; ``None`` when it is never sent or numeric."""
    if key in _NUMERIC or key not in {**_INSPECTION_FIELDS, **_DICTAMEN_FIELDS}:
        return None
    if key in _DATE_MAX_CHARS:
        return _DATE_MAX_CHARS[key]
    return LONG_MAX_CHARS if key in _LONG_FIELDS else SHORT_MAX_CHARS


def _entered(key: str, value: Any) -> Optional[Any]:
    """The value if the operator really entered one, else ``None``."""
    if value is None or isinstance(value, bool):
        return None
    if key in _NUMERIC or isinstance(value, (int, float)):
        # A number in a text field is the 0.0 default of an untouched numeric widget.
        number = float(value) if isinstance(value, (int, float)) else 0.0
        return number if key in _NUMERIC and number > 0 else None
    text = str(value).strip()
    return None if not text or text.casefold() in _PLACEHOLDERS else text


def _reading(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _advisor(advisor: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    result = fmt.current_result(advisor)  # a stale result is hidden by the panel: never print it
    return dict(result) if result else None


def build_context(ficha: Mapping[str, Any]) -> Dict[str, Any]:
    manual: Mapping[str, Any] = ficha.get("manual_data") or {}
    auto: Mapping[str, Any] = ficha.get("auto_data") or {}

    inspection: Dict[str, Any] = {}
    for source, target in _INSPECTION_FIELDS.items():
        value = _entered(source, manual.get(source))
        if value is not None:
            inspection[target] = value
    if dictamen.is_confirmed(ficha):  # a dictamen confirmed for other evidence is not sent
        for source, target in _DICTAMEN_FIELDS.items():
            value = _entered(source, manual.get(source))
            if value is not None:
                inspection[target] = value

    capture: Dict[str, float] = {}
    for source, target in _CAPTURE_FIELDS.items():
        value = _reading(manual.get(source))
        if value is not None:
            capture[target] = value

    inferences: List[Dict[str, Any]] = [
        dict(auto[key]) for key in dictamen.INFERENCE_KEYS if auto.get(key)
    ]
    return {
        "inspection": inspection,
        "capture_conditions": capture,
        "advisor": _advisor(ficha.get("advisor") or {}),
        "inferences": inferences,
    }


__all__ = ["LONG_MAX_CHARS", "SHORT_MAX_CHARS", "build_context", "max_chars"]
