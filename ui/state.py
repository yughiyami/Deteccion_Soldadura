"""Session state, the shared API client and step navigation."""

from __future__ import annotations

import hashlib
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
_WIDGET_PREFIXES = (
    "fld_", "adv_", "retry_", "manual_", "dictamen_",
    "pat_", "new_pat_", "pattern_", "weld_uploader", "surf_uploader",
)
_NONCE_KEY = "widget_nonce"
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
        "dictamen_evidence": None,  # fingerprint of the evidence the dictamen was confirmed for
        "report": None,  # {"pdf", "context", "evidence", "joint_id"} of the last generated PDF
        "photos": {},  # slot -> digest of the photo the slot's results belong to
        "step": 1,
    }


def ficha() -> Dict[str, Any]:
    if "ficha" not in st.session_state:
        st.session_state.ficha = new_ficha()
    return st.session_state.ficha


def widget_key(name: str) -> str:
    """A widget key versioned by the ficha: a new ficha gets brand-new widgets.

    Deleting a widget's session state does not make the browser forget its file or
    text while the widget stays mounted; a new key does (a new widget id).
    """
    return f"{name}_{st.session_state.get(_NONCE_KEY, 0)}"


def reset_ficha() -> None:
    for key in [k for k in st.session_state if str(k).startswith(_WIDGET_PREFIXES)]:
        del st.session_state[key]
    st.session_state[_NONCE_KEY] = st.session_state.get(_NONCE_KEY, 0) + 1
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


#: Photo slot -> (measurement kind, `auto_data` keys) that come from that photo.
_PHOTO_RESULTS = {
    "weld": ("vgroove", ("weld_inference", "weld_image")),
    "surface": ("contaminant", ("surface_inference", "surface_image")),
}


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def adopt_photo(slot: str, payload: bytes) -> None:
    """Record ``payload`` as the photo of ``slot``; a different photo drops the old results.

    Streamlit forgets an uploader when its step is left, so a missing upload says
    nothing: only a photo that differs from the recorded one invalidates results.
    Re-uploading the same bytes keeps them.
    """
    current, (kind, auto_keys) = ficha(), _PHOTO_RESULTS[slot]
    auto, photos = current["auto_data"], current.setdefault("photos", {})
    previous = photos.get(slot)
    if previous is None and auto.get(auto_keys[1]):
        previous = _digest(auto[auto_keys[1]])  # a session from before photos were recorded
    photos[slot] = digest = _digest(payload)
    if previous in (None, digest):
        return
    for key in auto_keys:
        auto.pop(key, None)
    dropped = current["measurements"].pop(kind, None) or {}
    current["recovery"].pop(dropped.get("measurement_id"), None)
    current["report"] = None
    if not current["measurements"]:
        current["joint_id"] = None  # nothing left measured: the next measurement is a new joint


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
    "adopt_photo",
    "client",
    "ficha",
    "go_to",
    "health",
    "new_ficha",
    "remember_joint",
    "reset_ficha",
    "store_measurement",
    "upload_bytes",
    "widget_key",
]
