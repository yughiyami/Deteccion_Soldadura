"""Optional ISO 17637 record inputs and the viewing-condition precaution.

Nothing here is required: every input starts empty and the ficha PDF prints
"No registrado" for whatever stays empty. The viewing-condition check is a
precaution only; it never disables a button or blocks a step.
"""

from __future__ import annotations

import streamlit as st

import fichas_config as fc
from ui import markup, precaution, state
from ui.components import ficha_fields


def render_notices() -> None:
    """The viewing-condition precaution (repeated wherever results are reviewed)."""
    for notice in precaution.capture_notices(state.ficha()["manual_data"]):
        st.markdown(
            markup.banner("warn", precaution.CAPTURE_NOTICE_TITLE, notice),
            unsafe_allow_html=True,
        )


def render() -> None:
    data = state.ficha()["manual_data"]
    with st.expander("Registro de ensayo visual (ISO 17637, apartado 7) — opcional", expanded=False):
        st.caption(
            "Datos mínimos que ISO 17637 pide en el registro. Si no se completan, la ficha PDF "
            "los marca como «No registrado»; ninguno bloquea el flujo."
        )
        ficha_fields.render_grid(fc.ISO17637_FIELDS["manual"], data)

    st.markdown("#### Condiciones de observación (ISO 17637, apartado 4)")
    st.caption(
        "Opcional. Iluminancia ≥ 350 lx (se recomiendan 500 lx), distancia ≤ 600 mm y ángulo ≥ 30°. "
        "Fuera de estos valores solo se muestra una precaución y se registra en la ficha."
    )
    ficha_fields.render_grid(fc.OBSERVACION_FIELDS["manual"], data)
    render_notices()


__all__ = ["render", "render_notices"]
