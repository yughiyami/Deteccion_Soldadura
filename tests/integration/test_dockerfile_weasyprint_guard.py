"""Config guard: WeasyPrint's native libs live in the api image ONLY (task 4b.4).

Design: ADR "PDF library" — WeasyPrint "needs Pango/GTK — acceptable since we
control the Linux `api` container (add `libpango`, `libcairo`, `libgdk-pixbuf`);
UI container needs no PDF deps."

Same shape as the `--workers 1` (3a), OpenCV (3b) and thin-client (4a) guards:
the invariant is mechanical. Deleting `libpangocairo` from the api image while
tidying apt packages does not fail at build time — WeasyPrint imports fine and
blows up at the first `write_pdf()`, i.e. in production, on an operator's ficha
download. This test fails instead.

It asserts the Dockerfiles SAY the right thing. Proving the libraries actually
work needs a real image — that is `tests/integration/test_api_fichas.py` run
inside the container.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DOCKERFILE = REPO_ROOT / "Dockerfile"
UI_DOCKERFILE = REPO_ROOT / "Dockerfile.ui"
REQUIREMENTS = REPO_ROOT / "requirements.txt"

#: Debian bookworm (`python:3.11-slim`) package names. WeasyPrint loads Pango
#: and HarfBuzz through ctypes at RENDER time, so a missing one is invisible
#: until the first `write_pdf()`. `fonts-dejavu-core` is not optional either:
#: with no font on the system the text is laid out as empty boxes.
REQUIRED_NATIVE_PACKAGES = (
    "libpango-1.0-0",
    "libpangoft2-1.0-0",
    "libharfbuzz0b",
    "libgdk-pixbuf-2.0-0",
    "libcairo2",
    "fonts-dejavu-core",
)


@pytest.fixture(scope="module")
def apt_install_steps() -> str:
    """Every `RUN ... apt-get install ...` block, line continuations joined."""
    joined = re.sub(r"\\\s*\n\s*", " ", API_DOCKERFILE.read_text(encoding="utf-8"))
    steps = [
        line
        for line in joined.splitlines()
        if line.startswith("RUN") and "apt-get install" in line
    ]
    assert steps, "no apt-get install step in the api image"
    return " ".join(steps)


def test_the_api_image_apt_installs_every_weasyprint_native_dependency(
    apt_install_steps,
):
    missing = [
        package
        for package in REQUIRED_NATIVE_PACKAGES
        if package not in apt_install_steps
    ]

    assert not missing, f"api image is missing WeasyPrint native deps: {missing}"


def test_the_opencv_native_deps_are_still_there(apt_install_steps):
    """Adding the PDF stack must not have displaced Slice 3b's OpenCV libs."""
    assert "libgl1" in apt_install_steps
    assert "libglib2.0-0" in apt_install_steps


def test_weasyprint_is_pinned_for_the_api_image_only():
    requirements = REQUIREMENTS.read_text(encoding="utf-8")

    assert re.search(r"^weasyprint==", requirements, re.MULTILINE | re.IGNORECASE)


def test_the_template_engine_is_pinned_too():
    """The ficha template is Jinja2; nothing else in the stack requires it."""
    requirements = REQUIREMENTS.read_text(encoding="utf-8")

    assert re.search(r"^jinja2==", requirements, re.MULTILINE | re.IGNORECASE)


def test_the_ui_image_carries_none_of_the_pdf_native_stack():
    ui = UI_DOCKERFILE.read_text(encoding="utf-8").lower()

    for token in ("libpango", "libcairo", "libgdk-pixbuf", "apt-get install"):
        assert token not in ui, f"the thin ui image must not install {token!r}"


def test_the_api_image_ships_the_ficha_template():
    """`COPY . .` is what puts `api/templates/` in the image — keep it real."""
    assert (REPO_ROOT / "api" / "templates" / "ficha.html").is_file()
