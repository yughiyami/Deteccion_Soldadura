"""Widget values that outlive what justified them.

Bug 7: a contaminant auto-suggested from a replaced photo stays selected.
Bug 8: a golden pattern that is no longer listed is still used.
Bug 9: "Nueva ficha" leaves pattern widgets and uploaders behind.
"""

from __future__ import annotations

import pytest

from tests.unit import ui_fakes as fk
from ui.api_client import ApiConnectionError, ApiError

pytestmark = pytest.mark.unit

RED, BLUE = fk.png_bytes("red"), fk.png_bytes("blue")
OXIDE_SURFACE = {
    "surface_inference": fk.inference(
        fk.detection("Water_spot", analysis=fk.color_analysis("OXIDO", "RECLASIFICADO"))
    ),
    "surface_image": RED,
}


def oxide_session():
    at = fk.upload_app(step=1, auto_data=dict(OXIDE_SURFACE))
    at.session_state["_uploads"] = {"surf_uploader": RED}
    return at.run()


def contaminant(at) -> str:
    return at.selectbox(key="adv_contaminant").value


# --- bug 7 ------------------------------------------------------------------------------------


def test_the_suggested_contaminant_is_dropped_when_a_new_photo_replaces_its_evidence():
    at = oxide_session()
    assert contaminant(at) == "OXIDO"

    at.session_state["_uploads"] = {"surf_uploader": BLUE}
    at.run()

    assert contaminant(at) == "NINGUNO"
    assert at.session_state["ficha"]["advisor"]["suggested"] is None


def test_a_contaminant_the_operator_chose_is_kept_when_the_suggestion_goes_away():
    at = oxide_session()
    at.selectbox(key="adv_contaminant").select("ACEITE").run()

    at.session_state["_uploads"] = {"surf_uploader": BLUE}
    at.run()

    assert contaminant(at) == "ACEITE"


def test_a_contaminant_chosen_before_any_suggestion_is_never_touched():
    at = fk.upload_app(step=1).run()
    at.selectbox(key="adv_contaminant").select("OXIDO").run()
    at.session_state["_uploads"] = {"surf_uploader": RED}
    at.run()
    at.session_state["_uploads"] = {"surf_uploader": BLUE}
    at.run()

    assert contaminant(at) == "OXIDO"


def test_the_same_surface_photo_keeps_its_suggested_contaminant():
    at = oxide_session()

    at.session_state["_uploads"] = {"surf_uploader": bytes(RED)}
    at.run()

    assert contaminant(at) == "OXIDO"


def test_a_new_suggestion_still_replaces_the_previous_one():
    at = oxide_session()

    at.session_state["ficha"]["auto_data"]["surface_inference"] = fk.inference(
        fk.detection("Oil_spot", analysis=fk.color_analysis("ACEITE", "CONSISTENTE"))
    )
    at.run()

    assert contaminant(at) == "ACEITE"


# --- bug 8 ------------------------------------------------------------------------------------


def listed(id_="P-1"):
    return {"id": id_, "material": "A36", "lote": "L-1", "capture_date": "2026-12-11T19:14:52+00:00"}


def detect_contaminant(at):
    fk.click(at, "btn_contaminant")


def test_an_empty_pattern_list_clears_the_pattern_id():
    api = fk.FakeApi()
    at = fk.upload_app(api, step=1, pattern_id="OLD-PATTERN")
    at.session_state["_uploads"] = {"surf_uploader": RED}

    at.run()

    assert at.session_state["ficha"]["pattern_id"] is None
    detect_contaminant(at)
    assert "Seleccione o capture un patrón" in "\n".join(e.value for e in at.error)
    assert not [c for c in api.calls if c[0] == "inspect_contaminant"]


@pytest.mark.parametrize(
    "failure, shown",
    [
        (ApiError(500, "boom"), "No se pudieron listar los patrones (500): boom"),
        (ApiConnectionError("La API no respondió a tiempo."), "La API no respondió a tiempo."),
    ],
)
def test_a_failed_pattern_list_clears_the_pattern_id_and_says_why(failure, shown):
    api = fk.FakeApi()
    api.fail_with["list_patterns"] = failure
    at = fk.upload_app(api, step=1, pattern_id="OLD-PATTERN").run()

    assert at.session_state["ficha"]["pattern_id"] is None
    assert shown in [e.value for e in at.error]


def test_a_listed_pattern_is_still_selected():
    api = fk.FakeApi()
    api.patterns = [listed("P-1"), listed("P-2")]
    at = fk.upload_app(api, step=1).run()

    assert at.session_state["ficha"]["pattern_id"] == "P-1"
    at.selectbox[0].select_index(1).run()
    assert at.session_state["ficha"]["pattern_id"] == "P-2"


# --- bug 9 ------------------------------------------------------------------------------------


def field(at, label):
    return [f for f in at.text_input if f.label == label][0]


def new_ficha(at):
    return fk.click(at, "new_ficha")


def test_a_new_ficha_clears_the_pattern_filters_and_the_capture_fields():
    at = fk.upload_app(step=1).run()
    for label, value in (("Filtrar por material", "A36"), ("Filtrar por lote", "L-9"),
                         ("Material", "AISI 4140"), ("Lote", "L-2")):
        field(at, label).set_value(value)
    at.run()

    new_ficha(at)

    for label in ("Filtrar por material", "Filtrar por lote", "Material", "Lote"):
        assert field(at, label).value == "", label


def test_a_new_ficha_forgets_the_selected_pattern():
    api = fk.FakeApi()
    api.patterns = [listed("P-1"), listed("P-2")]
    at = fk.upload_app(api, step=1).run()
    at.selectbox[0].select_index(1).run()
    assert at.session_state["ficha"]["pattern_id"] == "P-2"

    new_ficha(at)

    assert at.selectbox[0].index == 0
    assert at.session_state["ficha"]["pattern_id"] == "P-1"


def test_a_new_ficha_does_not_keep_the_uploaded_photos():
    at = fk.upload_app(step=2)
    at.session_state["_browser_files"] = {"weld_uploader_0": RED}
    at.run()
    assert "btn_vgroove" in {b.key for b in at.button}

    new_ficha(at)
    at.session_state["ficha"]["step"] = 2
    at.run()

    assert "btn_vgroove" not in {b.key for b in at.button}
    assert at.session_state["ficha"]["photos"] == {}


def test_a_new_ficha_does_not_keep_the_surface_photo_or_the_pattern_reference():
    at = fk.upload_app(step=1)
    at.session_state["_browser_files"] = {"surf_uploader_0": RED, "pattern_ref_0": RED}
    at.run()
    assert "btn_surface" in {b.key for b in at.button}

    new_ficha(at)

    assert "btn_surface" not in {b.key for b in at.button}
    assert not at.exception


def test_a_new_ficha_drops_the_old_widget_state_keys():
    at = fk.upload_app(step=1).run()
    field(at, "Filtrar por material").set_value("A36")
    at.run()
    assert at.session_state["pat_material_0"] == "A36"

    new_ficha(at)

    assert "pat_material_0" not in at.session_state
    assert at.session_state["pat_material_1"] == ""
