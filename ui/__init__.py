"""Streamlit thin-client package (Slice 4a).

Spec: `welding-inspection` — "Deployment": the `ui` service is a Streamlit
process that calls the `api` service for ALL inference, measurement and ficha
operations. Nothing in this package may import `cv2`, `ultralytics`,
`onnxruntime`, `sqlite3` or the `api`/`modules` packages — the ui container does
not install them and `tests/integration/test_ui_thin_client_guard.py` fails if
one appears.

Layout:

* `api_client` — the whole HTTP surface, framework-free and unit-testable.
* `capture_guide` — Module B's capture-time ROI geometry (pure functions).
"""

from __future__ import annotations
