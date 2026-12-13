"""Step 4 — Dictamen e informe: inspector validation, ficha tables and the PDF."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import fichas_config as fc
from ui import dictamen, ficha_report, markup, state
from ui.api_client import ApiError, describe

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
    ficha["dictamen_evidence"] = dictamen.evidence_fingerprint(ficha)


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
            max_chars=ficha_report.max_chars("observaciones"),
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


def _report(ficha) -> None:
    """Build the PDF on the API from the data this session holds, then offer it."""
    joint_id = ficha["joint_id"]
    context = ficha_report.build_context(ficha)
    evidence = dictamen.evidence_fingerprint(ficha)
    if st.button("Generar ficha técnica (PDF)", key="build_ficha", type="primary"):
        try:
            pdf = state.client().build_ficha(joint_id, context)
        except ApiError as exc:
            st.error(describe(exc))
        except Exception as exc:  # unreachable host, refused connection
            st.error(f"No se pudo generar la ficha: {exc}")
        else:
            ficha["report"] = {"pdf": pdf, "context": context, "evidence": evidence, "joint_id": joint_id}
    built = ficha.get("report")
    if not built or built["joint_id"] != joint_id:
        return
    st.download_button(
        "Descargar ficha técnica (PDF)",
        data=built["pdf"],
        file_name=f"ficha-{joint_id}.pdf",
        mime="application/pdf",
        key="download_ficha",
    )
    if built["context"] != context or built.get("evidence") != evidence:
        st.caption("La ficha generada no incluye los últimos cambios de la sesión. Vuelva a generarla.")


def render() -> None:
    ficha = state.ficha()
    manual = ficha["manual_data"]
    st.markdown("### Dictamen e informe")

    _validation(ficha, manual)
    if dictamen.is_confirmed(ficha):
        final = manual.get("veredicto_final", "")
        st.markdown(
            markup.banner(_VERDICT_TONE.get(final, "neutral"), f"Dictamen confirmado: {final}"),
            unsafe_allow_html=True,
        )
    elif dictamen.needs_reconfirmation(ficha):
        st.markdown(
            markup.banner(
                "warn",
                "El dictamen debe confirmarse de nuevo",
                "Las mediciones o indicaciones cambiaron después de confirmarlo. "
                "El dictamen anterior no se incluye en la ficha PDF hasta que se confirme otra vez.",
            ),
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
        _report(ficha)
        url = state.client().ficha_url(ficha["joint_id"])
        st.markdown(f"[Versión básica (solo mediciones almacenadas)]({url})")
        st.caption(
            "El PDF lo genera el servicio API. «Generar» incluye los datos de esta sesión "
            "(registro ISO 17637, condiciones de observación, asistente, procedencia del modelo); "
            "la versión básica solo incluye las mediciones guardadas."
        )
    else:
        st.info("No hay mediciones asociadas: la ficha PDF se emite por cada junta medida.")

    nav = st.columns(2)
    nav[0].button("Volver a evaluación", key="back_3", on_click=state.go_to, args=(3,))
    nav[1].button("Nueva inspección", key="new_inspection", on_click=state.reset_ficha)


__all__ = ["render"]
