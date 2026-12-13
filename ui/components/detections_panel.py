"""Detections: KPIs, annotated photo, dynamic table and colour-filter cards."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import pandas as pd
import streamlit as st

from ui import detections as det
from ui import markup
from ui import terminology as terms
from ui.markup import esc

#: Annotated photo width; narrower containers still scale it down.
IMAGE_WIDTH_PX = 760

_AGREEMENT_TONE = {
    "CONSISTENTE": ("ok", "El color es compatible con la clase del modelo, pero no la confirma."),
    "CONTRADICHO": ("fail", "El color contradice la clase del modelo; la clase no se modifica."),
    "RECLASIFICADO": ("warn", "El color sugiere otra naturaleza de mancha que la clase del modelo."),
    "NO VERIFICADO": ("neutral", "El color no permite verificar la clase del modelo."),
}


def color_card_html(card: det.ColorCard) -> str:
    tone, meaning = _AGREEMENT_TONE.get(card.agreement, ("neutral", ""))
    lines = [
        f"<div>Indicación {card.number}: {esc(card.term)} "
        f"(clase del modelo <code>{esc(card.yolo_class)}</code>, confianza {card.confidence * 100:.1f} %)</div>",
        f"<div>Veredicto de color: <strong>{esc(card.verdict)}</strong>. {esc(meaning)}</div>",
    ]
    if card.cause:
        lines.append(f"<div>Causa: {esc(card.cause)}</div>")
    if card.caveat:
        lines.append(f"<div>Advertencia: {esc(card.caveat)}</div>")
    if card.metrics:
        metrics = " · ".join(f"{esc(label)}: {esc(value)}" for label, value in card.metrics)
        lines.append(f'<div class="ndt-muted">{metrics}</div>')
    return (
        f'<div class="ndt-banner {tone}" role="status">{markup.icon(tone, 22)}'
        f'<div class="body"><strong>{esc(card.agreement)}</strong>{"".join(lines)}</div></div>'
    )


def _table(rows) -> None:
    frame = pd.DataFrame(rows)
    # The pixel box is too wide for the table; the grid cell is what an operator reads.
    frame["Ubicación"] = frame["Ubicación"].str.split(" · ").str[0]
    if (frame["Color"] == det.NO_VALUE).all():
        frame = frame.drop(columns=["Color"])
    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        column_config={
            "#": st.column_config.NumberColumn("N.º", width=45),
            "Indicación": st.column_config.TextColumn("Indicación", width=135),
            "Clase del modelo": st.column_config.TextColumn("Clase del modelo", width=120),
            "Ref. ISO 6520-1": st.column_config.TextColumn("Ref. ISO 6520-1", width=120),
            "Confianza (%)": st.column_config.ProgressColumn(
                "Confianza", min_value=0, max_value=100, format="%.1f%%", color="primary", width=130
            ),
            "Ubicación": st.column_config.TextColumn("Ubicación", width=125),
            "Color": st.column_config.TextColumn("Color", width=250),
        },
    )


#: Shown when the surface model returns nothing: it was trained on greyscale
#: GC10-DET and has no rust class, so an empty result is not evidence of a clean surface.
SURFACE_EMPTY_NOTE = (
    "Sin detecciones no implica superficie limpia: el modelo de superficie no tiene clase de óxido. "
    "Verifique visualmente la presencia de óxido o contaminantes."
)


def render(
    payload: Mapping[str, Any],
    *,
    title: str,
    image_bytes: Optional[bytes] = None,
    empty_note: Optional[str] = None,
) -> None:
    summary = det.summarize(payload)
    st.markdown(f"#### {title}")
    top = "—" if summary.max_confidence is None else f"{summary.max_confidence * 100:.1f} %"
    st.markdown(
        markup.kpis(
            [
                ("Indicaciones totales", str(summary.indications)),
                ("Confianza máxima", top),
                ("Motor de inferencia", summary.engine),
            ]
        ),
        unsafe_allow_html=True,
    )
    st.caption(terms.INDICATION_NOTE)

    detections = payload.get("detections") or []
    if image_bytes and detections:
        st.image(det.annotate_image(image_bytes, detections), width=IMAGE_WIDTH_PX)
    if not detections:
        st.markdown(markup.banner("info", "Sin indicaciones", empty_note or "El modelo no devolvió detecciones."), unsafe_allow_html=True)
        return
    if summary.indications == 0 and summary.weld_located:
        # Localisation only. The tone is "info", never "ok": a located bead is not an
        # accepted bead, and "no defect" is never inferred from the Good Welding class.
        st.markdown(
            markup.banner("info", "Cordón localizado", terms.LOCALISATION_NOTE),
            unsafe_allow_html=True,
        )
    _table(det.build_rows(payload))
    for card in det.color_cards(payload):
        st.markdown(color_card_html(card), unsafe_allow_html=True)


__all__ = ["color_card_html", "render"]
