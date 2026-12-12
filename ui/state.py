"""Session state, the shared API client and step navigation."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Dict, Optional

import streamlit as st

from ui.api_client import ApiClient

NO_MEDIBLE = "NO MEDIBLE"

#: (step number, title, one-line scope)
STEPS = (
    (1, "1. Trazabilidad y pre-soldeo", "Patrón, superficie, ficha y asistente"),
    (2, "2. Inspección", "Junta en V y cordón"),
    (3, "3. Evaluación", "Mediciones y criterios"),
    (4, "4. Dictamen e informe", "Validación y ficha PDF"),
)

#: Widget-key prefixes cleared when a new ficha starts.
_WIDGET_PREFIXES = ("fld_", "adv_", "retry_", "manual_", "dictamen_")
_HEALTH_TTL_S = 20.0


def new_ficha() -> Dict[str, Any]:
    return {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "joint_id": None,
        "manual_data": {},
        "auto_data": {},
        "measurements": {},  # kind -> latest API response
        "recovery": {},  # measurement_id -> latest recovery state
        "pattern_id": None,
        "advisor": {},  # inputs, result, inputs_used, suggested
        "dictamen": False,
        "report": None,  # {"pdf", "context", "joint_id"} of the last generated PDF
        "step": 1,
    }


def ficha() -> Dict[str, Any]:
    if "ficha" not in st.session_state:
        st.session_state.ficha = new_ficha()
    return st.session_state.ficha


def reset_ficha() -> None:
    for key in [k for k in st.session_state if str(k).startswith(_WIDGET_PREFIXES)]:
        del st.session_state[key]
    st.session_state.ficha = new_ficha()
    st.session_state.pop("health", None)


@st.cache_resource
def _default_client() -> ApiClient:
    """One pooled HTTP client per Streamlit server process."""
    return ApiClient()


def client() -> ApiClient:
    """The API client; tests inject a fake through ``session_state['api_client']``."""
    return st.session_state.get("api_client") or _default_client()


def go_to(step: int) -> None:
    """Button callback: callbacks run before the script, so no `st.rerun()`."""
    ficha()["step"] = step


def remember_joint(response: Dict[str, Any]) -> None:
    """Every measurement response echoes the server-minted joint id."""
    if response.get("joint_id"):
        ficha()["joint_id"] = response["joint_id"]


def store_measurement(kind: str, response: Dict[str, Any]) -> None:
    ficha()["measurements"][kind] = response
    remember_joint(response)


def upload_bytes(uploaded) -> bytes:
    uploaded.seek(0)
    return uploaded.read()


def health(force: bool = False) -> Dict[str, Any]:
    """API liveness, cached briefly so a rerun does not cost a request each time."""
    cached = st.session_state.get("health")
    if cached and not force and time.monotonic() - cached["at"] < _HEALTH_TTL_S:
        return cached
    try:
        info = {"ok": True, "detail": client().health()}
    except Exception as exc:  # unreachable host, refused connection, 5xx
        info = {"ok": False, "detail": str(exc)}
    info["at"] = time.monotonic()
    st.session_state["health"] = info
    return info


def acceptance_criteria() -> Optional[Dict[str, Any]]:
    """Limits from the API; ``None`` when unreachable (gauges then show no bands).

    Only a successful answer is cached, so a restarted API is picked up.
    """
    cached = st.session_state.get("criteria")
    if cached:
        return cached
    try:
        criteria = client().acceptance_criteria()
    except Exception:
        return None
    st.session_state["criteria"] = criteria
    return criteria


__all__ = [
    "NO_MEDIBLE",
    "STEPS",
    "acceptance_criteria",
    "client",
    "ficha",
    "go_to",
    "health",
    "new_ficha",
    "remember_joint",
    "reset_ficha",
    "store_measurement",
    "upload_bytes",
]
