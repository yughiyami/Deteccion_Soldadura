"""Config guard: the `ui` service is a THIN CLIENT (Slice 4a, tasks 4a.1/4a.4/4a.5).

Spec: `welding-inspection` — "Deployment": two services, and the `ui` service
"SHALL call the `api` service for all inference and ficha operations".

Same shape as the `--workers 1` and OpenCV guards: the invariant is enforced
MECHANICALLY. Re-adding `from ultralytics import YOLO` to `app.py` "just for a
quick preview", or letting the ui image pull `opencv-contrib-python` back in,
fails here instead of quietly resurrecting the monolith inside the ui container.

These tests read files. They do not build images — that needs a Docker daemon.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
APP = REPO_ROOT / "app.py"
COMPOSE = REPO_ROOT / "docker-compose.yml"
UI_DOCKERFILE = REPO_ROOT / "Dockerfile.ui"
UI_REQUIREMENTS = REPO_ROOT / "requirements-ui.txt"
API_DOCKERFILE = REPO_ROOT / "Dockerfile"

#: Anything that would mean inference, CV or database work happening in the ui
#: container instead of behind the API.
FORBIDDEN_UI_IMPORTS = {
    "cv2",
    "ultralytics",
    "onnxruntime",
    "sqlite3",
    "torch",
    "weasyprint",
    "api",
    "modules",
}


def _imported_roots(source: str) -> set:
    roots = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8")) or {}


# --- task 4a.1: no local inference / CV / DB in the UI --------------------


def test_app_imports_nothing_that_would_run_inference_locally():
    offenders = _imported_roots(APP.read_text(encoding="utf-8")) & FORBIDDEN_UI_IMPORTS

    assert not offenders, (
        f"app.py is the thin client; these imports belong behind the API: {sorted(offenders)}"
    )


def test_app_never_loads_a_model_file():
    text = APP.read_text(encoding="utf-8")

    assert "YOLO(" not in text
    assert ".pt" not in text
    assert ".onnx" not in text


def test_the_ui_package_itself_stays_thin():
    """Recursive: `ui/components/` and `ui/views/` are part of the thin client."""
    paths = sorted((REPO_ROOT / "ui").rglob("*.py"))
    assert any(path.parent.name == "views" for path in paths), "subpackages not scanned"
    for path in paths:
        offenders = _imported_roots(path.read_text(encoding="utf-8")) & FORBIDDEN_UI_IMPORTS
        assert not offenders, f"{path.relative_to(REPO_ROOT)} imports {sorted(offenders)}"


def test_no_ui_module_loads_a_model_file():
    for path in sorted((REPO_ROOT / "ui").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert "YOLO(" not in text and ".onnx" not in text, path.name


def test_the_dockerfile_copies_every_subpackage_the_app_imports():
    """`COPY ui/ ./ui/` is recursive; a per-file COPY would miss new subpackages."""
    assert "COPY ui/ ./ui/" in UI_DOCKERFILE.read_text(encoding="utf-8")


# --- task 4a.4: two services ----------------------------------------------


def test_compose_declares_exactly_the_api_and_ui_services(compose):
    assert set(compose.get("services", {})) == {"api", "ui"}


def test_the_ui_publishes_8501_and_depends_on_the_api(compose):
    ui = compose["services"]["ui"]

    assert any(str(port).endswith("8501") for port in ui.get("ports", []))
    assert "api" in (ui.get("depends_on") or {})


def test_the_ui_is_told_where_the_api_lives(compose):
    environment = compose["services"]["ui"].get("environment") or []
    rendered = " ".join(environment) if isinstance(environment, list) else str(environment)

    assert "INSPECTION_API_URL" in rendered
    assert "api:8000" in rendered


def test_each_service_builds_from_its_own_dockerfile(compose):
    assert compose["services"]["api"]["build"]["dockerfile"] == "Dockerfile"
    assert compose["services"]["ui"]["build"]["dockerfile"] == "Dockerfile.ui"


def test_the_api_and_ui_share_the_data_volume_for_nothing(compose):
    """Only the api touches the database; the ui must not mount the data dir."""
    ui_volumes = " ".join(compose["services"]["ui"].get("volumes") or [])

    assert "/app/data" not in ui_volumes


# --- task 4a.5: the separation is real, not cosmetic ----------------------


def _ui_requirement_lines() -> str:
    """The requirement lines only — the file's prose explains what is banned."""
    return "\n".join(
        line.strip().lower()
        for line in UI_REQUIREMENTS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def test_the_ui_image_does_not_install_the_heavy_native_stack():
    requirements = _ui_requirement_lines()

    for package in ("opencv", "onnxruntime", "ultralytics", "weasyprint", "torch", "fastapi"):
        assert package not in requirements, f"{package} has no business in the ui image"


def test_the_ui_image_installs_streamlit_and_an_http_client():
    requirements = _ui_requirement_lines()

    assert "streamlit" in requirements
    assert "httpx" in requirements


def test_the_ui_dockerfile_uses_only_the_ui_requirements():
    text = UI_DOCKERFILE.read_text(encoding="utf-8")

    assert "requirements-ui.txt" in text
    assert not re.search(r"pip install[^\n]*\brequirements\.txt", text), (
        "the ui image must not install the api's requirements.txt"
    )


def test_the_api_image_ships_the_entrypoint_script_executable():
    text = API_DOCKERFILE.read_text(encoding="utf-8")

    assert "api-entrypoint.sh" in text
    assert "chmod" in text
