"""Config guard: the OpenCV conflict fix must stay in the image (task 3b.7).

Design: "Dependencies: OpenCV package conflict" — the uninstall step plus a
`cv2.aruco` smoke check is the verified-workable fix.

Same shape as the `--workers 1` guard from Slice 3a: the invariant is enforced
MECHANICALLY, so someone tidying the Dockerfile has to delete a failing test
rather than silently reintroduce the three-cv2-distributions race that breaks
both CV modules' ArUco calls at runtime.

This asserts the Dockerfile SAYS the right thing. It cannot assert the image
BUILDS — that needs a Docker daemon and is CI's job.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

DOCKERFILE = Path(__file__).resolve().parents[2] / "Dockerfile"


@pytest.fixture(scope="module")
def install_step() -> str:
    """The single RUN block that installs requirements, joined into one line."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    # Re-join line continuations so a multi-line RUN is one logical command.
    joined = re.sub(r"\\\s*\n\s*", " ", text)
    steps = [
        line
        for line in joined.splitlines()
        if line.startswith("RUN") and "pip install" in line
    ]
    assert len(steps) == 1, f"expected exactly one pip install RUN, found {len(steps)}"
    return steps[0]


def test_the_bare_and_headless_opencv_wheels_are_uninstalled(install_step):
    assert "pip uninstall -y" in install_step
    assert "opencv-python " in install_step + " "
    assert "opencv-python-headless" in install_step


def test_the_uninstall_lives_in_the_same_run_layer_as_the_install(install_step):
    """A separate RUN would leave a layer where all three variants coexist."""
    assert install_step.index("pip install") < install_step.index("pip uninstall")


def test_contrib_is_force_reinstalled_last(install_step):
    """Measured 2026-08-02: the uninstall alone leaves a cv2 without `aruco`.

    All three wheels write the same `cv2/` tree, so removing the bare wheel
    deletes files that now belong to contrib. Contrib must be rewritten AFTER
    the uninstall, and must be the final writer into `cv2/`.
    """
    assert "--force-reinstall" in install_step
    assert install_step.index("pip uninstall") < install_step.index("--force-reinstall")
    assert install_step.index("--force-reinstall") < install_step.index("cv2.aruco")


def test_the_contrib_version_is_not_duplicated_in_the_dockerfile(install_step):
    """The pin lives in requirements.txt; the build reads it, never repeats it."""
    assert "opencv-contrib-python==" not in install_step.replace(
        "'^opencv-contrib-python=='", ""
    )


def test_an_aruco_smoke_check_runs_after_the_uninstall(install_step):
    assert "cv2.aruco" in install_step, "no cv2.aruco smoke check in the build"
    assert install_step.index("pip uninstall") < install_step.index("cv2.aruco")


def test_the_smoke_check_actually_instantiates_a_dictionary(install_step):
    """`import cv2.aruco` alone would pass on a stub; build a real dictionary."""
    assert "getPredefinedDictionary" in install_step
    assert "DICT_" in install_step


def test_contrib_opencv_is_the_pinned_requirement():
    requirements = (DOCKERFILE.parent / "requirements.txt").read_text(encoding="utf-8")

    assert re.search(r"^opencv-contrib-python==", requirements, re.MULTILINE)
