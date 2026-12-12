"""Step 3 — Evaluación: measurements against the acceptance criteria."""

from __future__ import annotations

import streamlit as st

from ui import advisor_format, markup, precaution, state
from ui.components import detections_panel, iso_record, measurements

_SECTIONS = (
    ("contaminant", "Módulo A — Contaminación superficial"),
    ("vgroove", "Módulo B — Metrología de la junta en V"),
)


def _electrical_precautions() -> None:
    ficha = state.ficha()
    data = ficha["manual_data"]
    notices = precaution.electrical_notices(
        advisor_format.current_result(ficha["advisor"]), data.get("amperaje"), data.get("voltaje")
    )
    for notice in notices:
        st.markdown(markup.banner("warn", "Parámetro eléctrico fuera del rango recomendado", notice.text), unsafe_allow_html=True)


def render() -> None:
    ficha = state.ficha()
    auto = ficha["auto_data"]
    st.markdown("### Evaluación")

    _electrical_precautions()
    iso_record.render_notices()

    has_results = bool(ficha["measurements"]) or bool(
        auto.get("surface_inference") or auto.get("weld_inference")
    )
    if not has_results:
        st.info("Todavía no hay mediciones ni indicaciones registradas para esta junta.")

    for kind, label in _SECTIONS:
        response = ficha["measurements"].get(kind)
        if not response:
            continue
        st.markdown(f"#### {label}")
        measurements.render_measurement(
            kind,
            pattern_id=ficha["pattern_id"] if kind == "contaminant" else None,
            bbox=(tuple(auto.get("bbox", ())) or None) if kind == "vgroove" else None,
            with_gauges=True,
        )
        st.divider()

    for key, title in (
        ("surface_inference", "Indicaciones de superficie"),
        ("weld_inference", "Indicaciones del cordón"),
    ):
        if auto.get(key):
            detections_panel.render(auto[key], title=title)
            st.divider()

    nav = st.columns(2)
    nav[0].button("Volver a inspección", key="back_2", on_click=state.go_to, args=(2,))
    nav[1].button("Continuar al dictamen", key="next_4", type="primary", on_click=state.go_to, args=(4,))


__all__ = ["render"]
