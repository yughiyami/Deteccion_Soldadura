"""Pre-weld surface inspection: Module A (contamination) and the surface YOLO model."""

from __future__ import annotations

import streamlit as st

from ui import state
from ui.api_client import ApiError, describe
from ui.components import detections_panel, image_guard, measurements


def render() -> None:
    api, ficha = state.client(), state.ficha()
    auto = ficha["auto_data"]
    with st.expander("Inspección de superficie (pre-soldeo)", expanded=True):
        surf_file = st.file_uploader(
            "Imagen de la superficie del material base",
            type=["jpg", "jpeg", "png"],
            key=state.widget_key("surf_uploader"),
        )
        payload = state.upload_bytes(surf_file) if surf_file is not None else None
        if payload is not None and image_guard.load_or_report(payload) is not None:
            state.adopt_photo("surface", payload)
            if not auto.get("surface_inference"):
                left, _ = st.columns([3, 2])
                left.image(payload, caption="Superficie del material base", width="stretch")
            cols = st.columns(2)
            if cols[0].button("Detectar contaminación (Módulo A)", key="btn_contaminant"):
                if not ficha["pattern_id"]:
                    st.error("Seleccione o capture un patrón dorado primero.")
                else:
                    try:
                        response = api.inspect_contaminant(
                            image_bytes=payload,
                            filename=surf_file.name,
                            pattern_id=ficha["pattern_id"],
                            joint_id=ficha["joint_id"],
                        )
                    except ApiError as exc:
                        st.error(describe(exc))
                    else:
                        state.store_measurement("contaminant", response)
            if cols[1].button("Detectar indicaciones de superficie (YOLO)", key="btn_surface"):
                try:
                    result = api.infer("surface", image_bytes=payload, filename=surf_file.name)
                except ApiError as exc:
                    st.error(describe(exc))
                else:
                    auto["surface_inference"], auto["surface_image"] = result, payload

        measurements.render_measurement(
            "contaminant", pattern_id=ficha["pattern_id"], with_gauges=True
        )
        if auto.get("surface_inference"):
            detections_panel.render(
                auto["surface_inference"],
                title="Indicaciones de superficie",
                image_bytes=auto.get("surface_image"),
                empty_note=detections_panel.SURFACE_EMPTY_NOTE,
            )


__all__ = ["render"]
