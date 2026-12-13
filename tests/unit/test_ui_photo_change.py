"""A different photo must not keep the previous photo's results (bug 1)."""

from __future__ import annotations

import pytest

from tests.unit import ui_fakes as fk

pytestmark = pytest.mark.unit

RED, BLUE = fk.png_bytes("red"), fk.png_bytes("blue")


def weld_session(api=None):
    """Step 2 with photo RED measured and inspected, a PDF built and a recovery noted."""
    api = api or fk.FakeApi()
    at = fk.upload_app(api, step=2)
    at.session_state["_uploads"] = {"weld_uploader": RED}
    at.run()
    fk.click(at, "btn_vgroove")
    fk.click(at, "btn_weld")
    ficha = at.session_state["ficha"]
    ficha["report"] = {"pdf": b"%PDF", "context": {}, "joint_id": "J-1"}
    ficha["recovery"]["M-1"] = {"attempts": 1}
    return at


def test_a_different_weld_photo_drops_its_measurement_inference_recovery_and_pdf():
    at = weld_session()
    assert at.session_state["ficha"]["measurements"]["vgroove"]["verdict"] == "APROBADO"

    at.session_state["_uploads"] = {"weld_uploader": BLUE}
    at.run()

    ficha = at.session_state["ficha"]
    assert "vgroove" not in ficha["measurements"]
    assert "weld_inference" not in ficha["auto_data"] and "weld_image" not in ficha["auto_data"]
    assert "M-1" not in ficha["recovery"]
    assert ficha["report"] is None
    assert not at.exception


def test_with_nothing_measured_left_the_next_measurement_mints_a_new_joint():
    at = weld_session()

    at.session_state["_uploads"] = {"weld_uploader": BLUE}
    at.run()

    assert at.session_state["ficha"]["joint_id"] is None
    fk.click(at, "btn_vgroove")
    assert at.session_state["api_client"].calls[-1][1]["joint_id"] is None


def test_a_different_weld_photo_keeps_the_surface_measurement_and_the_joint():
    at = weld_session()
    ficha = at.session_state["ficha"]
    ficha["measurements"]["contaminant"] = fk.CONTAMINANT_OK
    ficha["auto_data"]["surface_inference"] = fk.inference(fk.detection("Oil_spot"))

    at.session_state["_uploads"] = {"weld_uploader": BLUE}
    at.run()

    assert "contaminant" in ficha["measurements"] and ficha["auto_data"]["surface_inference"]
    assert ficha["joint_id"] == "J-1"


def test_uploading_the_same_bytes_again_keeps_the_results():
    at = weld_session()

    at.session_state["_uploads"] = {"weld_uploader": bytes(RED)}
    at.run()

    ficha = at.session_state["ficha"]
    assert ficha["measurements"]["vgroove"] and ficha["auto_data"]["weld_inference"]
    assert ficha["report"] is not None


def test_leaving_and_coming_back_without_a_new_upload_keeps_the_results():
    at = weld_session()

    at.session_state["_uploads"] = {}  # Streamlit drops the uploader when the step is left
    fk.click(at, "next_3")
    fk.click(at, "back_2")

    ficha = at.session_state["ficha"]
    assert ficha["measurements"]["vgroove"] and ficha["auto_data"]["weld_inference"]


def test_after_coming_back_a_different_photo_still_drops_the_old_results():
    at = weld_session()
    at.session_state["_uploads"] = {}
    fk.click(at, "next_3")
    fk.click(at, "back_2")

    at.session_state["_uploads"] = {"weld_uploader": BLUE}
    at.run()

    assert "vgroove" not in at.session_state["ficha"]["measurements"]


def test_after_coming_back_the_original_photo_is_still_the_same_photo():
    at = weld_session()
    at.session_state["_uploads"] = {}
    fk.click(at, "next_3")
    fk.click(at, "back_2")

    at.session_state["_uploads"] = {"weld_uploader": RED}
    at.run()

    assert at.session_state["ficha"]["measurements"]["vgroove"]


def test_removing_the_photo_keeps_the_results_until_another_photo_replaces_them():
    at = weld_session()

    at.session_state["_uploads"] = {}
    at.run()

    assert at.session_state["ficha"]["measurements"]["vgroove"]
    at.session_state["_uploads"] = {"weld_uploader": BLUE}
    at.run()
    assert "vgroove" not in at.session_state["ficha"]["measurements"]


def test_a_photo_that_already_has_stored_detections_of_another_photo_replaces_them():
    """Sessions that predate the photo record still compare against the stored image."""
    at = fk.upload_app(
        step=2,
        auto_data={"weld_inference": fk.inference(fk.detection("Crack"), model="weld"), "weld_image": RED},
    )
    at.session_state["_uploads"] = {"weld_uploader": BLUE}

    at.run()

    assert "weld_inference" not in at.session_state["ficha"]["auto_data"]


def surface_session():
    api = fk.FakeApi()
    api.patterns = [{"id": "P-1", "material": "A36", "lote": "L-1", "capture_date": None}]
    at = fk.upload_app(api, step=1)
    at.session_state["_uploads"] = {"surf_uploader": RED}
    at.run()
    fk.click(at, "btn_contaminant")
    fk.click(at, "btn_surface")
    ficha = at.session_state["ficha"]
    ficha["report"] = {"pdf": b"%PDF", "context": {}, "joint_id": "J-1"}
    ficha["recovery"]["C-1"] = {"attempts": 1}
    return at


def test_a_different_surface_photo_drops_its_measurement_inference_recovery_and_pdf():
    at = surface_session()
    ficha = at.session_state["ficha"]
    assert ficha["measurements"]["contaminant"] and ficha["auto_data"]["surface_inference"]

    at.session_state["_uploads"] = {"surf_uploader": BLUE}
    at.run()

    assert "contaminant" not in ficha["measurements"]
    assert "surface_inference" not in ficha["auto_data"] and "surface_image" not in ficha["auto_data"]
    assert "C-1" not in ficha["recovery"]
    assert ficha["report"] is None
    assert ficha["joint_id"] is None


def test_the_same_surface_photo_and_a_step_round_trip_keep_the_results():
    at = surface_session()

    at.session_state["_uploads"] = {"surf_uploader": bytes(RED)}
    at.run()
    at.session_state["_uploads"] = {}
    fk.click(at, "next_2")
    fk.click(at, "back_1")

    ficha = at.session_state["ficha"]
    assert ficha["measurements"]["contaminant"] and ficha["auto_data"]["surface_inference"]
