"""Golden pattern (Module A reference): select an existing one or capture a new one."""

from __future__ import annotations

from typing import Optional, Tuple

import streamlit as st

from ui import state
from ui.api_client import ApiError, describe
from ui.capture_guide import format_rect, guide_bbox
from ui.components import image_guard


def pattern_label(pattern: dict) -> str:
    """One selectbox line: material, lot, capture date to the minute and a short id."""
    captured = str(pattern.get("capture_date") or "")
    date = captured[:16].replace("T", " ") if len(captured) >= 16 else captured or "sin fecha"
    return f"{pattern['material']} / {pattern['lote']} — {date} ({str(pattern['id'])[:8]})"


def explain_error(exc: ApiError) -> Tuple[str, Optional[str]]:
    """Operator-facing text for a failed pattern capture.

    A 422 is the module's ArUco rejection of the reference frame: a capture
    rejection, NOT a NO MEDIBLE, so it never enters the recovery flow.
    """
    if exc.status_code == 422:
        return (
            f"Captura de patrón RECHAZADA por el módulo: {exc.detail}",
            "El patrón no se guardó. Coloque el marcador ArUco completo y visible "
            "dentro del encuadre y repita la captura.",
        )
    return describe(exc), None


def _capture_form() -> None:
    api, ficha = state.client(), state.ficha()
    with st.form("new_pattern"):
        st.markdown("**Capturar patrón nuevo**")
        ref_file = st.file_uploader(
            "Imagen de referencia (debe contener el marcador ArUco)",
            type=["jpg", "jpeg", "png"],
            key=state.widget_key("pattern_ref"),
        )
        cols = st.columns(2)
        material = cols[0].text_input("Material", key=state.widget_key("new_pat_material"))
        lote = cols[1].text_input("Lote", key=state.widget_key("new_pat_lote"))
        use_guide_roi = st.checkbox("Usar la guía de encuadre como ROI de inspección", value=True)
        if not st.form_submit_button("Capturar patrón"):
            return
    if ref_file is None or not material or not lote:
        st.error("Imagen, material y lote son obligatorios.")
        return
    payload = state.upload_bytes(ref_file)
    reference = image_guard.load_or_report(payload)
    if reference is None:
        return
    roi = format_rect(guide_bbox(*reference.size)) if use_guide_roi else None
    try:
        record = api.create_pattern(
            image_bytes=payload, filename=ref_file.name, material=material, lote=lote, roi=roi
        )
    except ApiError as exc:
        title, hint = explain_error(exc)
        st.error(title)
        if hint:
            st.info(hint)
    except Exception as exc:
        st.error(f"No se pudo contactar la API: {exc}")
    else:
        ficha["pattern_id"] = record["id"]
        st.success(f"Patrón capturado: {record['id']}")
        st.rerun()


def render() -> None:
    api, ficha = state.client(), state.ficha()
    with st.expander("Patrón dorado (Módulo A)", expanded=True):
        st.caption(
            "El patrón dorado es la referencia estadística de material limpio. "
            "Se selecciona uno existente o se captura uno nuevo."
        )
        cols = st.columns(2)
        material_filter = cols[0].text_input("Filtrar por material", key=state.widget_key("pat_material"))
        lote_filter = cols[1].text_input("Filtrar por lote", key=state.widget_key("pat_lote"))

        patterns = []
        try:
            patterns = api.list_patterns(material=material_filter, lote=lote_filter)
        except ApiError as exc:
            st.error(describe(exc, "No se pudieron listar los patrones"))
        except Exception as exc:
            st.error(f"No se pudo contactar la API: {exc}")

        if patterns:
            labels = {
                pattern_label(p): p["id"] for p in patterns
            }
            chosen = st.selectbox("Patrón dorado", list(labels), key=state.widget_key("pattern_choice"))
            ficha["pattern_id"] = labels[chosen]
        else:
            # What the operator cannot see must not be used: no list, no pattern.
            ficha["pattern_id"] = None
            st.info("No hay patrones para ese filtro. Capture uno nuevo abajo.")
        _capture_form()


__all__ = ["explain_error", "render"]
