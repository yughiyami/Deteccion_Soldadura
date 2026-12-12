"""Page chrome: theme injection, step indicator and the system-status sidebar."""

from __future__ import annotations

import streamlit as st

from ui import markup, state, theme
from ui.api_client import api_base_url
from ui.markup import esc


def inject_theme() -> None:
    st.markdown(theme.global_css(), unsafe_allow_html=True)


def step_indicator(current: int) -> None:
    items = []
    for number, title, scope in state.STEPS:
        css = "ndt-step done" if number < current else "ndt-step"
        aria = ' aria-current="step"' if number == current else ""
        items.append(
            f'<div class="{css}" role="listitem"{aria}><b>{esc(title)}</b><small>{esc(scope)}</small></div>'
        )
    st.markdown(
        f'<div class="ndt-steps" role="list" aria-label="Pasos de la inspección">{"".join(items)}</div>',
        unsafe_allow_html=True,
    )


def sidebar() -> None:
    with st.sidebar:
        st.markdown("### Consola de inspección")
        info = state.health()
        criteria = state.acceptance_criteria()
        rows = [
            ("API", api_base_url()),
            ("Conexión", markup.chip("ok", "Conectada") if info["ok"] else markup.chip("fail", "Sin conexión")),
            ("Criterios", markup.chip("ok", "Cargados") if criteria else markup.chip("warn", "No disponibles")),
        ]
        if info["ok"]:
            workers = (info["detail"] or {}).get("workers")
            if workers is not None:
                rows.append(("Procesos", str(workers)))
        body = "".join(
            f'<div class="row"><span class="ndt-muted">{esc(k)}</span><span>{v if k in ("Conexión", "Criterios") else esc(v)}</span></div>'
            for k, v in rows
        )
        st.markdown(f'<div class="ndt-sys">{body}</div>', unsafe_allow_html=True)
        if not info["ok"]:
            st.caption(f"Detalle: {info['detail']}")
        if st.button("Actualizar estado", key="refresh_health", width="stretch"):
            state.health(force=True)
            st.rerun()

        st.divider()
        st.markdown("**Navegación**")
        current = state.ficha()["step"]
        for number, title, _ in state.STEPS:
            st.button(
                title.replace(". ", r"\. ", 1),  # "1. x" would render as a markdown list
                key=f"nav_{number}",
                on_click=state.go_to,
                args=(number,),
                disabled=number == current,
                width="stretch",
            )
        st.divider()
        st.button("Nueva ficha", key="new_ficha", on_click=state.reset_ficha, width="stretch")


__all__ = ["inject_theme", "sidebar", "step_indicator"]
