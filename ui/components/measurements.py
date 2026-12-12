"""Verdicts, gauges and the guided recapture for Modules A and B.

Two behaviours are spec-load-bearing and must not be "tidied":

* **NO MEDIBLE causes are printed VERBATIM** from the API response. There is no
  translation table and no closed list of causes: the `measurement-recovery`
  taxonomy is non-exhaustive, so a new module cause reaches the operator
  without a UI change.
* The recapture limit and the manual entry are enforced by the API; this file
  only renders what it reports.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

import streamlit as st

from ui import gauges, markup, rule_names, state
from ui.api_client import ApiError
from ui.gauges import Limit
from ui.markup import esc

NO_MEDIBLE = state.NO_MEDIBLE

#: Manual-entry field sets, keyed exactly like the module result fields the API
#: validates (`api.storage.recovery.evaluate_manual_value`).
MANUAL_FIELDS = {
    "vgroove": [
        ("angle_deg", "Ángulo incluido medido (°)", 0.0, 180.0, 60.0),
        ("root_gap_mm", "Separación de raíz medida (mm)", 0.0, 50.0, 2.5),
    ],
    "contaminant": [
        ("global_area_pct", "Área contaminada global medida (%)", 0.0, 100.0, 0.0),
        ("critical_area_pct", "Área contaminada en subzona crítica (%)", 0.0, 100.0, 0.0),
    ],
}

#: Display scales used ONLY when the API gave no limits. They are not thresholds.
_FALLBACK_SCALES = {
    "angle_deg": (0.0, 120.0),
    "root_gap_mm": (0.0, 10.0),
    "global_area_pct": (0.0, 10.0),
    "critical_area_pct": (0.0, 10.0),
}
_UNITS = {"angle_deg": "°", "root_gap_mm": "mm", "global_area_pct": "%", "critical_area_pct": "%"}


def measure_value(response: Mapping[str, Any], key: str) -> Optional[float]:
    """A measured value; manual entries nest theirs under ``value``."""
    if response.get(key) is not None:
        return response[key]
    nested = response.get("value")
    return nested.get(key) if isinstance(nested, Mapping) else None


def verdict_banner(response: Mapping[str, Any]) -> str:
    verdict = response.get("verdict", "?")
    if verdict == NO_MEDIBLE:
        # VERBATIM: whatever the module said, straight to the operator.
        return markup.banner("warn", NO_MEDIBLE, response.get("cause"))
    if verdict == "RECHAZADO":
        # Rule names are translated for display only; the stored strings are unchanged.
        rules = "; ".join(rule_names.display_all(response.get("fired_rules")))
        return markup.banner("fail", "RECHAZADO", f"Reglas incumplidas: {rules}" if rules else None)
    if verdict == "APROBADO":
        return markup.banner("ok", "APROBADO", "Dentro de los criterios de aceptación.")
    return markup.banner("neutral", str(verdict))


def render_verdict(response: Mapping[str, Any]) -> None:
    st.markdown(verdict_banner(response), unsafe_allow_html=True)
    if response.get("provenance"):
        st.caption(f"Procedencia del valor: {response['provenance']}")


def _limit(criteria: Optional[Mapping[str, Any]], group: str, key: str) -> Optional[Limit]:
    try:
        return Limit.from_payload(criteria[group][key])  # type: ignore[index]
    except (KeyError, TypeError):
        return None


def _gauge(render, label: str, response, criteria, group: str, key: str, decimals: int = 1) -> str:
    limit = _limit(criteria, group, key)
    return render(
        label=label,
        value=measure_value(response, key),
        limit=limit,
        scale=None if limit else _FALLBACK_SCALES[key],
        unit=_UNITS[key],
        decimals=decimals,
    )


def gauge_panel(kind: str, response: Mapping[str, Any], criteria: Optional[Mapping[str, Any]]) -> str:
    if kind == "vgroove":
        cells = [
            _gauge(gauges.angular_gauge, "Ángulo incluido del bisel", response, criteria, "vgroove", "angle_deg"),
            _gauge(gauges.linear_gauge, "Separación de raíz", response, criteria, "vgroove", "root_gap_mm", 2),
        ]
    else:
        cells = [
            _gauge(gauges.linear_gauge, "Área contaminada global", response, criteria, "contaminant", "global_area_pct", 2),
            _gauge(gauges.linear_gauge, "Área contaminada en subzona crítica", response, criteria, "contaminant", "critical_area_pct", 2),
        ]
    return f'<div class="ndt-gauges">{"".join(cells)}</div>'


def render_gauges(kind: str, response: Mapping[str, Any]) -> None:
    criteria = state.acceptance_criteria()
    if not criteria:
        st.markdown(
            markup.banner(
                "neutral",
                "Límites de aceptación no disponibles",
                "No se pudieron leer los límites desde la API; se muestran los valores sin bandas.",
            ),
            unsafe_allow_html=True,
        )
    st.markdown(gauge_panel(kind, response, criteria), unsafe_allow_html=True)
    if kind == "vgroove" and response.get("K_px_mm") is not None:
        st.caption(f"Escala de calibración K: {response['K_px_mm']:.2f} px/mm")


def render_recovery(kind: str, response: Mapping[str, Any], *, pattern_id=None, bbox=None) -> None:
    """Guided recapture for a NO MEDIBLE measurement.

    Spec: `measurement-recovery` — "Guided Recapture on NO MEDIBLE",
    "Recapture Attempt Limit", "Manual Inspector Entry".
    """
    measurement_id = response.get("measurement_id")
    if not measurement_id:
        return
    api, ficha = state.client(), state.ficha()
    recovery = ficha["recovery"].get(measurement_id, {})
    attempts = recovery.get("attempts", 0)
    cause = recovery.get("last_cause") or response.get("cause")

    st.markdown("#### Recaptura guiada")
    st.markdown(
        markup.banner("warn", "Causa diagnosticada por el módulo", cause), unsafe_allow_html=True
    )
    st.caption(f"Intentos de recaptura usados: {attempts} de 3")

    if not recovery.get("unlocked_manual"):
        retry = st.file_uploader(
            "Nueva captura corrigiendo la causa indicada",
            type=["jpg", "jpeg", "png"],
            key=f"retry_{measurement_id}",
        )
        if retry is not None and st.button("Reintentar medición", key=f"retry_btn_{measurement_id}"):
            try:
                outcome = api.recovery_attempt(
                    measurement_id,
                    image_bytes=state.upload_bytes(retry),
                    filename=retry.name,
                    pattern_id=pattern_id,
                    bbox=bbox,
                )
            except ApiError as exc:
                st.error(f"La API rechazó la recaptura ({exc.status_code}): {exc.detail}")
            else:
                ficha["recovery"][measurement_id] = outcome
                if outcome.get("verdict") != NO_MEDIBLE and outcome.get("measurement"):
                    state.store_measurement(kind, outcome["measurement"])
                    st.success("Medición recuperada con la nueva captura.")
                st.rerun()
        return

    st.warning(
        "Se agotaron los 3 intentos de recaptura. Queda habilitada la carga manual del "
        "inspector; el valor se evalúa con las mismas reglas AWS D1.1 y se marca con "
        "procedencia «manual»."
    )
    with st.form(f"manual_{measurement_id}"):
        values = {
            key: st.number_input(label, min_value=low, max_value=high, value=default, step=0.1)
            for key, label, low, high, default in MANUAL_FIELDS[kind]
        }
        if st.form_submit_button("Registrar medición manual"):
            try:
                record = api.recovery_manual(measurement_id, values)
            except ApiError as exc:
                st.error(f"Carga manual rechazada ({exc.status_code}): {exc.detail}")
            else:
                state.store_measurement(kind, {**record, "cause": None})
                st.success(
                    f"Registrada como {record.get('verdict')} (procedencia: {record.get('provenance')})."
                )
                st.rerun()


def render_measurement(kind: str, *, pattern_id=None, bbox=None, with_gauges: bool = False) -> None:
    response = state.ficha()["measurements"].get(kind)
    if not response:
        return
    render_verdict(response)
    if response.get("verdict") == NO_MEDIBLE:
        render_recovery(kind, response, pattern_id=pattern_id, bbox=bbox)
    elif with_gauges:
        render_gauges(kind, response)


__all__ = [
    "MANUAL_FIELDS",
    "gauge_panel",
    "measure_value",
    "render_gauges",
    "render_measurement",
    "render_recovery",
    "render_verdict",
    "verdict_banner",
]
