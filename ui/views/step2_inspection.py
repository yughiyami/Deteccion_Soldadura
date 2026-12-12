"""Step 2 — Inspección: V-groove metrology (Module B) and weld bead detections."""

from __future__ import annotations

import io

import streamlit as st
from PIL import Image, ImageDraw

from ui import state, theme
from ui.api_client import ApiError
from ui.capture_guide import (
    DEFAULT_HEIGHT_FRACTION,
    DEFAULT_WIDTH_FRACTION,
    format_rect,
    guide_bbox,
)
from ui.components import detections_panel, measurements


def draw_capture_guide(image: Image.Image, bbox) -> Image.Image:
    """Overlay the fixed capture guide so the operator can align the joint."""
    preview = image.copy().convert("RGB")
    x, y, width, height = bbox
    draw = ImageDraw.Draw(preview)
    thickness = max(2, min(preview.size) // 200)
    colour = tuple(int(theme.ACCENT[i : i + 2], 16) for i in (1, 3, 5))
    draw.rectangle([x - 1, y - 1, x + width + 1, y + height + 1], outline=(18, 22, 26), width=thickness + 2)
    draw.rectangle([x, y, x + width, y + height], outline=colour, width=thickness)
    return preview


def render() -> None:
    api, ficha = state.client(), state.ficha()
    auto = ficha["auto_data"]
    st.markdown("### Inspección")
    st.caption(
        "El encuadre fijo define el ROI que el Módulo B mide. Alinee la junta dentro "
        "del recuadro antes de capturar; no hay dibujo libre."
    )
    cols = st.columns(2)
    width_fraction = cols[0].slider(
        "Ancho de la guía (fracción del encuadre)", 0.20, 1.0, DEFAULT_WIDTH_FRACTION, 0.05
    )
    height_fraction = cols[1].slider(
        "Alto de la guía (fracción del encuadre)", 0.20, 1.0, DEFAULT_HEIGHT_FRACTION, 0.05
    )
    uploaded = st.file_uploader("Cargar imagen de la junta o del cordón", type=["jpg", "jpeg", "png"], key="weld_uploader")

    if uploaded is not None:
        payload = state.upload_bytes(uploaded)
        if auto.get("weld_image") not in (None, payload):
            auto.pop("weld_inference", None)
            auto.pop("weld_image", None)
        with Image.open(io.BytesIO(payload)) as frame:
            bbox = guide_bbox(*frame.size, width_fraction=width_fraction, height_fraction=height_fraction)
            preview = draw_capture_guide(frame, bbox)
        auto["bbox"] = list(bbox)
        if not auto.get("weld_inference"):
            left, _ = st.columns([3, 2])
            left.image(preview, caption=f"Guía de encuadre (ROI enviado): {format_rect(bbox)}", width="stretch")

        actions = st.columns(2)
        if actions[0].button("Medir junta en V (Módulo B)", key="btn_vgroove"):
            try:
                response = api.inspect_vgroove(
                    image_bytes=payload, filename=uploaded.name, bbox=bbox, joint_id=ficha["joint_id"]
                )
            except ApiError as exc:
                st.error(f"Error {exc.status_code}: {exc.detail}")
            else:
                state.store_measurement("vgroove", response)
        if actions[1].button("Detectar indicaciones del cordón (YOLO)", key="btn_weld"):
            try:
                auto["weld_inference"] = api.infer("weld", image_bytes=payload, filename=uploaded.name)
                auto["weld_image"] = payload
            except ApiError as exc:
                st.error(f"Error {exc.status_code}: {exc.detail}")

    measurements.render_measurement(
        "vgroove", bbox=tuple(auto.get("bbox", ())) or None, with_gauges=True
    )
    if auto.get("weld_inference"):
        detections_panel.render(
            auto["weld_inference"], title="Indicaciones del cordón", image_bytes=auto.get("weld_image")
        )

    nav = st.columns(2)
    nav[0].button("Volver a trazabilidad", key="back_1", on_click=state.go_to, args=(1,))
    nav[1].button("Continuar a evaluación", key="next_3", type="primary", on_click=state.go_to, args=(3,))


__all__ = ["draw_capture_guide", "render"]
