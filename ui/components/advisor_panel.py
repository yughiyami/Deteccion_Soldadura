"""Pre-weld advisor: inputs, calculation and "apply to ficha".

Streamlit semantics handled here:

* No `st.form`: a form defers its widgets, and inputs must be able to mark the
  shown recommendation as stale on every change.
* A widget with a `key` cannot be reassigned after it is instantiated in the
  same run, so every assignment happens (a) BEFORE the widget is created
  (seeding, colour-filter suggestion) or (b) inside an `on_click` callback,
  which Streamlit runs before the script. That is how "Aplicar a la ficha"
  fills the traceability inputs that sit above the advisor.
* Widget state is dropped when the user leaves the page, so the inputs are
  mirrored to `ficha["advisor"]` after rendering and re-seeded from it.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import streamlit as st

from ui import advisor_format as fmt
from ui import detections, markup, state
from ui.api_client import ApiError, describe
from ui.components import advisor_result

_KEYS = (
    "adv_material", "adv_load", "adv_thickness", "adv_temp_unknown", "adv_temp",
    "adv_lowtemp", "adv_galvanized", "adv_contaminant",
)
NO_CONTAMINANT = fmt.NO_CONTAMINANT
_CONTAMINANT_LABELS = {NO_CONTAMINANT: "Ninguno detectado", "OXIDO": "Óxido", "ACEITE": "Aceite"}
DEFAULT_THICKNESS_MM = 10.0
DEFAULT_TEMP_C = 20.0


def _options() -> Optional[Dict[str, Any]]:
    cached = st.session_state.get("advisor_options")
    if cached:
        return cached
    try:
        options = state.client().advisor_options()
    except Exception:
        return None
    st.session_state["advisor_options"] = options
    return options


def _seed(options: Dict[str, Any], advisor: Dict[str, Any]) -> None:
    saved = advisor.get("inputs", {})
    defaults = {
        "adv_material": options["materials"][0]["id"],
        "adv_load": options["loads"][0]["id"],
        "adv_thickness": DEFAULT_THICKNESS_MM,
        "adv_temp_unknown": True,
        "adv_temp": DEFAULT_TEMP_C,
        "adv_lowtemp": False,
        "adv_galvanized": False,
        "adv_contaminant": NO_CONTAMINANT,
    }
    for key in _KEYS:
        if key not in st.session_state:
            st.session_state[key] = saved.get(key, defaults[key])
    # A new colour-filter verdict pre-fills the contaminant; the operator can edit it.
    suggestion = detections.suggest_contaminant(state.ficha()["auto_data"].get("surface_inference"))
    previous = advisor.get("suggested")
    if suggestion != previous:
        advisor["suggested"] = suggestion
        if suggestion:
            st.session_state["adv_contaminant"] = suggestion
        elif st.session_state["adv_contaminant"] == previous:
            # The evidence is gone; only a value still equal to it was never chosen by hand.
            st.session_state["adv_contaminant"] = NO_CONTAMINANT


def _apply() -> None:
    """`on_click` callback: runs before the script, so widget keys may be assigned."""
    ficha = state.ficha()
    advisor = ficha["advisor"]
    for key, value in fmt.ficha_update(advisor["result"]).items():
        ficha["manual_data"][key] = value
        st.session_state[f"fld_{key}"] = value
    advisor["applied_for"] = dict(advisor["inputs_used"])


def _inputs_form(options: Dict[str, Any]) -> Dict[str, Any]:
    materials = {m["id"]: m["label"] for m in options["materials"]}
    loads = {m["id"]: m["label"] for m in options["loads"]}
    left, right = st.columns(2)
    with left:
        st.selectbox("Material base", list(materials), format_func=materials.get, key="adv_material")
        st.number_input(
            "Espesor de la pieza más gruesa (mm)", min_value=0.1,
            max_value=float(options["thickness_max_mm"]), step=0.5, key="adv_thickness",
        )
        st.checkbox("Servicio a baja temperatura", key="adv_lowtemp")
    with right:
        st.selectbox("Tipo de carga", list(loads), format_func=loads.get, key="adv_load")
        unknown = st.checkbox("Temperatura del metal base desconocida", key="adv_temp_unknown")
        st.number_input(
            "Temperatura del metal base (°C)",
            min_value=float(options["base_metal_temp_min_c"]),
            max_value=float(options["base_metal_temp_max_c"]),
            step=1.0, key="adv_temp", disabled=unknown,
        )
        st.checkbox("Pieza galvanizada", key="adv_galvanized")
    contaminants = [NO_CONTAMINANT, *options.get("contaminants", ["OXIDO", "ACEITE"])]
    st.selectbox(
        "Contaminante en la superficie",
        contaminants,
        format_func=lambda value: _CONTAMINANT_LABELS.get(value, str(value)),
        key="adv_contaminant",
        help="Se completa con el filtro colorimétrico cuando su veredicto es concluyente; es editable.",
    )
    if st.session_state["adv_contaminant"] and st.session_state["adv_contaminant"] == (
        state.ficha()["advisor"].get("suggested")
    ):
        st.caption("Contaminante completado por el filtro colorimétrico; puede editarlo.")

    return {
        "material": st.session_state["adv_material"],
        "load": st.session_state["adv_load"],
        "thickness_mm": float(st.session_state["adv_thickness"]),
        "base_metal_temp_c": None if unknown else float(st.session_state["adv_temp"]),
        "low_temperature_service": bool(st.session_state["adv_lowtemp"]),
        "contaminant": None
        if st.session_state["adv_contaminant"] == NO_CONTAMINANT
        else st.session_state["adv_contaminant"],
        "galvanized": bool(st.session_state["adv_galvanized"]),
    }


def render() -> None:
    advisor = state.ficha()["advisor"]
    st.markdown("#### Asistente pre-soldeo")
    st.caption(
        "Recomendación orientativa de consumible, parámetros y precalentamiento. "
        "No sustituye un WPS calificado."
    )
    options = _options()
    if options is None:
        st.markdown(
            markup.banner(
                "warn",
                "Asistente no disponible",
                "No se pudieron leer las opciones desde la API. La ficha se puede completar a mano.",
            ),
            unsafe_allow_html=True,
        )
        return

    _seed(options, advisor)
    inputs = _inputs_form(options)
    advisor["inputs"] = {key: st.session_state[key] for key in _KEYS}

    if st.button("Calcular recomendación", key="adv_calculate", type="primary"):
        try:
            result = state.client().recommend_preweld(**inputs)
        except ApiError as exc:
            st.error(describe(exc, "El asistente rechazó los datos"))
        except Exception as exc:
            st.error(f"No se pudo contactar el asistente: {exc}")
        else:
            advisor["result"], advisor["inputs_used"] = result, dict(inputs)
            advisor.pop("applied_for", None)

    result = advisor.get("result")
    if not result:
        return
    if fmt.is_stale(inputs, advisor.get("inputs_used")):
        st.markdown(
            markup.banner(
                "warn",
                "Recomendación desactualizada",
                "Cambió algún dato de entrada. Calcule de nuevo; la recomendación anterior "
                "se oculta para que no se use por error.",
            ),
            unsafe_allow_html=True,
        )
        return

    advisor_result.render(result)
    st.button(
        "Aplicar a la ficha de trazabilidad", key="adv_apply", on_click=_apply,
        help="Completa Material base, Consumible y Proceso. Voltaje y corriente no se tocan: son valores medidos.",
    )
    if advisor.get("applied_for") == advisor["inputs_used"]:
        st.caption(
            "Aplicado: Material base, Consumible y Proceso. Voltaje y corriente se "
            "registran con los valores medidos en la máquina."
        )


__all__ = ["render"]
