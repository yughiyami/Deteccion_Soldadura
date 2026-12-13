"""A corrupt upload is reported in Spanish; it never reaches Pillow-dependent code (bug 6)."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image, ImageFile

from tests.unit import ui_fakes as fk
from ui.components import image_guard

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _pillow_defaults(monkeypatch):
    """WeasyPrint flips this process-wide on import; the UI process never loads it."""
    monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", False)


def noisy(fmt: str) -> bytes:
    """A real image that compresses badly, so cutting it leaves a decodable header."""
    pixels = np.random.default_rng(0).integers(0, 255, (120, 160, 3), dtype=np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, fmt)
    return buffer.getvalue()


GARBAGE = b"this is not an image"
TRUNCATED_PNG = noisy("PNG")[:2000]
TRUNCATED_JPEG = noisy("JPEG")[:1500]
BAD_UPLOADS = {"garbage": GARBAGE, "empty": b"", "truncated png": TRUNCATED_PNG, "truncated jpeg": TRUNCATED_JPEG}


# --- the helper --------------------------------------------------------------------------------


def test_a_valid_image_is_returned_fully_decoded():
    image = image_guard.load_image(fk.png_bytes("red", (30, 20)))

    assert image.size == (30, 20)
    assert image.getpixel((0, 0)) == (255, 0, 0)


@pytest.mark.parametrize("payload", BAD_UPLOADS.values(), ids=BAD_UPLOADS.keys())
def test_an_unreadable_image_raises_one_error_with_a_spanish_message(payload):
    with pytest.raises(image_guard.UnreadableImage) as excinfo:
        image_guard.load_image(payload)

    assert "no se pudo leer" in str(excinfo.value).lower()


def test_a_decompression_bomb_is_rejected_with_its_own_message(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)

    with pytest.raises(image_guard.UnreadableImage) as excinfo:
        image_guard.load_image(fk.png_bytes("red", (200, 100)))

    assert "demasiado grande" in str(excinfo.value)


# --- the pages -----------------------------------------------------------------------------------


def errors(at) -> str:
    return "\n".join(e.value for e in at.error)


def type_into(at, label, value):
    [field for field in at.text_input if field.label == label][0].set_value(value)


def buttons(at):
    return {b.key for b in at.button}


@pytest.mark.parametrize("payload", BAD_UPLOADS.values(), ids=BAD_UPLOADS.keys())
def test_step_2_reports_an_unreadable_photo_and_offers_no_measurement(payload):
    at = fk.upload_app(step=2)
    at.session_state["_uploads"] = {"weld_uploader": payload}

    at.run()

    assert not at.exception
    assert "no se pudo leer" in errors(at).lower()
    assert not {"btn_vgroove", "btn_weld"} & buttons(at)
    assert {"back_1", "next_3"} <= buttons(at)


def test_step_2_reports_a_decompression_bomb(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    at = fk.upload_app(step=2)
    at.session_state["_uploads"] = {"weld_uploader": fk.png_bytes("red", (200, 100))}

    at.run()

    assert not at.exception and "demasiado grande" in errors(at)
    assert "btn_vgroove" not in buttons(at)


@pytest.mark.parametrize("payload", BAD_UPLOADS.values(), ids=BAD_UPLOADS.keys())
def test_the_surface_panel_reports_an_unreadable_photo_and_offers_no_detection(payload):
    at = fk.upload_app(step=1)
    at.session_state["_uploads"] = {"surf_uploader": payload}

    at.run()

    assert not at.exception
    assert "no se pudo leer" in errors(at).lower()
    assert not {"btn_contaminant", "btn_surface"} & buttons(at)


def test_a_corrupt_photo_does_not_discard_the_results_of_the_previous_one():
    at = fk.upload_app(step=2)
    at.session_state["_uploads"] = {"weld_uploader": fk.png_bytes("red")}
    at.run()
    fk.click(at, "btn_vgroove")

    at.session_state["_uploads"] = {"weld_uploader": GARBAGE}
    at.run()

    assert at.session_state["ficha"]["measurements"]["vgroove"]


@pytest.mark.parametrize("payload", [GARBAGE, TRUNCATED_PNG], ids=["garbage", "truncated"])
def test_capturing_a_pattern_from_an_unreadable_reference_is_reported_and_not_sent(payload):
    api = fk.FakeApi()
    at = fk.upload_app(api, step=1)
    at.session_state["_uploads"] = {"pattern_ref": payload}
    at.run()
    type_into(at, "Material", "A36")
    type_into(at, "Lote", "L-1")

    [b for b in at.button if b.label == "Capturar patrón"][0].click()
    at.run()

    assert not at.exception
    assert "no se pudo leer" in errors(at).lower()
    assert not [call for call in api.calls if call[0] == "create_pattern"]


def test_capturing_a_pattern_without_the_guide_roi_still_checks_the_image():
    api = fk.FakeApi()
    at = fk.upload_app(api, step=1)
    at.session_state["_uploads"] = {"pattern_ref": GARBAGE}
    at.run()
    type_into(at, "Material", "A36")
    type_into(at, "Lote", "L-1")
    at.checkbox[0].uncheck()

    [b for b in at.button if b.label == "Capturar patrón"][0].click()
    at.run()

    assert "no se pudo leer" in errors(at).lower()
    assert not [call for call in api.calls if call[0] == "create_pattern"]


def test_a_readable_reference_is_still_captured():
    api = fk.FakeApi()
    api.patterns = [{"id": "P-NEW", "material": "A36", "lote": "L-1", "capture_date": None}]
    at = fk.upload_app(api, step=1)
    at.session_state["_uploads"] = {"pattern_ref": fk.png_bytes("red")}
    at.run()
    type_into(at, "Material", "A36")
    type_into(at, "Lote", "L-1")

    [b for b in at.button if b.label == "Capturar patrón"][0].click()
    at.run()

    assert [call for call in api.calls if call[0] == "create_pattern"]
    assert at.session_state["ficha"]["pattern_id"] == "P-NEW"
