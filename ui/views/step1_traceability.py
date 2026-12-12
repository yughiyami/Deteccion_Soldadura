"""Step 1 — Trazabilidad y pre-soldeo: golden pattern, surface, ficha and advisor."""

from __future__ import annotations

import streamlit as st

import fichas_config as fc
from ui import state
from ui.components import advisor_panel, ficha_fields, iso_record, pattern_panel, surface_panel


def render() -> None:
    ficha = state.ficha()
    data = ficha["manual_data"]

    st.markdown("### Trazabilidad y pre-soldeo")
    pattern_panel.render()
    surface_panel.render()

    st.markdown("#### Ficha de trazabilidad")
    ficha_fields.render_grid(fc.TRAZABILIDAD_FIELDS["manual"], data)
    st.divider()
    advisor_panel.render()

    st.divider()
    left, right = st.columns(2)
    with left:
        st.markdown("#### Geometría (configuración)")
        for field in fc.GEOMETRIA_FIELDS["manual"]:
            ficha_fields.render_field(field, data)
    with right:
        st.markdown("#### Dimensionalidad (datos)")
        for field in fc.DIMENSIONALIDAD_FIELDS["manual"]:
            ficha_fields.render_field(field, data)
    st.markdown("#### Defectología (normativa)")
    for field in fc.DEFECTOLOGIA_FIELDS["manual"]:
        ficha_fields.render_field(field, data)

    st.divider()
    iso_record.render()

    st.button(
        "Guardar y continuar a Inspección", key="next_2", type="primary",
        on_click=state.go_to, args=(2,),
    )


__all__ = ["render"]
