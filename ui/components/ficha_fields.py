"""Manual ficha inputs backed by `ficha["manual_data"]`.

Widgets use the key `fld_<field key>`. Streamlit drops a widget's state when the
page is left, so values are mirrored to `manual_data` after every render and
used to seed the widget when it comes back (the `fichas_config` keys are the
wire names and do not change).
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Sequence

import streamlit as st


def field_key(key: str) -> str:
    return f"fld_{key}"


def render_field(field: Mapping[str, Any], data: Dict[str, Any]) -> None:
    key, widget_key = field["key"], field_key(field["key"])
    kind = field["type"]
    if widget_key not in st.session_state:
        if kind == "number":
            st.session_state[widget_key] = float(data.get(key) or 0.0)
        elif kind == "selectbox":
            saved = data.get(key)
            st.session_state[widget_key] = saved if saved in field["options"] else field["options"][0]
        else:
            st.session_state[widget_key] = data.get(key) or ""
    if kind == "number":
        st.number_input(field["label"], key=widget_key, step=float(field.get("step", 1.0)))
    elif kind == "selectbox":
        st.selectbox(field["label"], field["options"], key=widget_key)
    else:
        st.text_input(field["label"], key=widget_key)
    data[key] = st.session_state[widget_key]


def render_grid(fields: Sequence[Mapping[str, Any]], data: Dict[str, Any], columns: int = 3) -> None:
    cols = st.columns(columns)
    for index, field in enumerate(fields):
        with cols[index % columns]:
            render_field(field, data)


__all__ = ["field_key", "render_field", "render_grid"]
