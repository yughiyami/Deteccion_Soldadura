"""Streamlit thin client for the welding-inspection platform: an NDT console.

Spec: `welding-inspection` — "Deployment": the `ui` service is a Streamlit
process reachable at http://localhost:8501 that calls the `api` service for ALL
inference, measurement, recovery and ficha operations.

WHAT THIS FILE IS NOT ALLOWED TO DO
-----------------------------------
No model loading, no OpenCV, no ONNX Runtime, no database. Every operation is an
HTTP call through `ui.api_client.ApiClient`; the only image handling left is
Pillow, to draw boxes and the capture guide.
`tests/integration/test_ui_thin_client_guard.py` fails the build if that regresses.

This file is only the entry point: page setup, chrome and routing. Each step of
the operator flow lives in `ui/views/`, reusable pieces in `ui/components/`.

Two behaviours are spec-load-bearing and must not be "tidied":

* **NO MEDIBLE causes are printed VERBATIM** from the API response. There is no
  translation table and no closed list of causes anywhere in the UI: the
  `measurement-recovery` taxonomy is explicitly non-exhaustive, so a new module
  cause must reach the operator without a UI change.
* **The golden-pattern 422 is shown as the operator-facing rejection it is**
  (no ArUco marker in the reference frame), not as a generic failure. It is a
  capture rejection, NOT a NO MEDIBLE, and it never enters the recovery flow.
"""

from __future__ import annotations

import streamlit as st

from ui import state
from ui.components import chrome
from ui.views import (
    step1_traceability,
    step2_inspection,
    step3_evaluation,
    step4_report,
)

st.set_page_config(
    page_title="Consola de inspección de soldadura",
    page_icon=":material/search_check:",
    layout="wide",
)

VIEWS = {
    1: step1_traceability.render,
    2: step2_inspection.render,
    3: step3_evaluation.render,
    4: step4_report.render,
}

chrome.inject_theme()
chrome.sidebar()

st.title("Consola de inspección de soldadura")
current = state.ficha()["step"]
chrome.step_indicator(current)
VIEWS[current]()
