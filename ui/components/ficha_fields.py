"""Manual ficha inputs backed by `ficha["manual_data"]`.

Widgets use the key `fld_<field key>`. Streamlit drops a widget's state when the
page is left, so values are mirrored to `manual_data` after every render and
used to seed the widget when it comes back (the `fichas_config` keys are the
wire names and do not change).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Mapping, Optional, Sequence

import streamlit as st

from ui.ficha_report import max_chars


def field_key(key: str) -> str:
    return f"fld_{key}"


def _saved_date(value: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def render_field(field: Mapping[str, Any], data: Dict[str, Any]) -> None:
    """One manual input.

    ``optional_number`` and ``date`` start EMPTY and stay ``None`` until the
    operator enters something: a 0 would be indistinguishable from a reading.
    """
    key, widget_key = field["key"], field_key(field["key"])
    kind = field["type"]
    if widget_key not in st.session_state:
        if kind == "number":
            st.session_state[widget_key] = float(data.get(key) or 0.0)
        elif kind == "optional_number":
            if data.get(key) is not None:
                st.session_state[widget_key] = float(data[key])
        elif kind == "date":
            if _saved_date(data.get(key)) is not None:
                st.session_state[widget_key] = _saved_date(data.get(key))
        elif kind == "selectbox":
            saved = data.get(key)
            st.session_state[widget_key] = saved if saved in field["options"] else field["options"][0]
        else:
            st.session_state[widget_key] = data.get(key) or ""
    if kind == "number":
        st.number_input(field["label"], key=widget_key, step=float(field.get("step", 1.0)))
    elif kind == "optional_number":
        st.number_input(
            field["label"], key=widget_key, value=None, step=float(field.get("step", 1.0)),
            min_value=field.get("min"), max_value=field.get("max"),
        )
    elif kind == "date":
        st.date_input(field["label"], key=widget_key, value=None, format="YYYY-MM-DD")
    elif kind == "selectbox":
        st.selectbox(field["label"], field["options"], key=widget_key)
    else:
        st.text_input(field["label"], key=widget_key, max_chars=max_chars(key))
    value = st.session_state.get(widget_key)
    data[key] = value.isoformat() if kind == "date" and value is not None else value


def render_grid(fields: Sequence[Mapping[str, Any]], data: Dict[str, Any], columns: int = 3) -> None:
    cols = st.columns(columns)
    for index, field in enumerate(fields):
        with cols[index % columns]:
            render_field(field, data)


__all__ = ["field_key", "render_field", "render_grid"]
