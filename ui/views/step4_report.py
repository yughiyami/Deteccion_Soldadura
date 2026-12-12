"""Step 4 — Dictamen e informe: inspector validation, ficha tables and the PDF."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import fichas_config as fc
from ui import dictamen, markup, state

_VERDICT_TONE = {"APROBADO": "ok", "RECHAZADO": "fail"}


def _ficha_table(title: str, manual_fields, auto_fields) -> None:
    manual, auto = state.ficha()["manual_data"], state.ficha()["auto_data"]
    st.markdown(f"#### {title}")
    rows = {field["label"]: manual.get(field["key"], "-") for field in manual_fields}
    rows.update({field["label"]: auto.get(field["key"], "-") for field in auto_fields})
    st.dataframe(
        pd.DataFrame([(k, str(v)) for k, v in rows.items()], columns=["Campo", "Valor"]),
        hide_index=True,
        width="stretch",
    )


def _confirm(observations: str, verdict: str) -> None:
    ficha = state.ficha()
    ficha["manual_data"]["observaciones"] = observations
    ficha["manual_data"]["veredicto_final"] = verdict
    ficha["dictamen"] = True


def _validation(ficha, manual) -> None:
    """The inspector's verdict: no default, and no approving against the record."""
    st.markdown("#### Validación del inspector")
    previous = manual.get("veredicto_final")
    # Outside the form so the notice below reacts as soon as a verdict is picked.
    verdict = st.selectbox(
        "Dictamen final",
        dictamen.OPTIONS,
        index=dictamen.OPTIONS.index(previous) if previous in dictamen.OPTIONS else None,
        placeholder="Seleccione el dictamen",
        key="dictamen_verdict",
    )
    preview = dictamen.decide(verdict, None, ficha["measurements"])
    if preview.needs_justification:
        st.markdown(
            markup.banner(
                "fail",
                "Dictamen en conflicto con la evidencia",
                " ".join(preview.conflicts)
                + " Escriba la justificación en las observaciones para poder confirmar.",
            ),
            unsafe_allow_html=True,
        )
    with st.form("validation_form"):
        observations = st.text_area(
            "Observaciones del inspector",
            value=manual.get("observaciones", ""),
            key="dictamen_observations",
        )
        submitted = st.form_submit_button(
            "Confirmar dictamen", type="primary", disabled=verdict not in dictamen.OPTIONS
        )
    if submitted:
        decision = dictamen.decide(verdict, observations, ficha["measurements"])
        if decision.can_confirm:
            _confirm(observations, verdict)
        else:
            st.error(decision.message)


def render() -> None:
    ficha = state.ficha()
    manual = ficha["manual_data"]
    st.markdown("### Dictamen e informe")

    _validation(ficha, manual)
    if ficha["dictamen"]:
        final = manual.get("veredicto_final", "")
        st.markdown(
            markup.banner(_VERDICT_TONE.get(final, "neutral"), f"Dictamen confirmado: {final}"),
            unsafe_allow_html=True,
        )

    tabs = st.tabs(["Trazabilidad", "Geometría", "Defectología", "Dimensionalidad"])
    for tab, (title, config) in zip(
        tabs,
        (
            ("Ficha de trazabilidad", fc.TRAZABILIDAD_FIELDS),
            ("Ficha de geometría de cordón", fc.GEOMETRIA_FIELDS),
            ("Ficha de defectología", fc.DEFECTOLOGIA_FIELDS),
            ("Ficha de dimensionalidad", fc.DIMENSIONALIDAD_FIELDS),
        ),
    ):
        with tab:
            _ficha_table(title, config["manual"], config["automatic"])

    st.divider()
    if ficha["joint_id"]:
        url = state.client().ficha_url(ficha["joint_id"])
        st.markdown(f"[Descargar ficha técnica (PDF)]({url})")
        st.caption("El PDF lo genera el servicio API (GET /fichas/{joint_id}.pdf).")
    else:
        st.info("No hay mediciones asociadas: la ficha PDF se emite por cada junta medida.")

    nav = st.columns(2)
    nav[0].button("Volver a evaluación", key="back_3", on_click=state.go_to, args=(3,))
    nav[1].button("Nueva inspección", key="new_inspection", on_click=state.reset_ficha)


__all__ = ["render"]
