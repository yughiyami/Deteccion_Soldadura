"""Transport failures and unreadable replies reach the operator as messages (bug 4),
and a FastAPI validation list is readable (bug 10)."""

from __future__ import annotations

import httpx
import pytest

from tests.unit import ui_fakes as fk
from ui.api_client import ApiClient, ApiConnectionError, ApiError

pytestmark = pytest.mark.unit

PNG = fk.png_bytes("red")


def client_replying(reply) -> ApiClient:
    """An ApiClient whose transport answers with ``reply(request)``."""
    transport = httpx.MockTransport(reply)
    return ApiClient("http://api:8000", client=httpx.Client(transport=transport, base_url="http://api:8000"))


def client_failing(exc: Exception) -> ApiClient:
    def reply(request):
        raise exc

    return client_replying(reply)


def measure(api: ApiClient):
    return api.inspect_vgroove(image_bytes=PNG, filename="a.png", bbox=(1, 2, 30, 40))


# --- the client translates transport failures ----------------------------------------------


def test_a_timeout_becomes_an_api_error_that_warns_the_operation_may_be_stored():
    with pytest.raises(ApiError) as excinfo:
        measure(client_failing(httpx.ReadTimeout("slow")))

    error = excinfo.value
    assert isinstance(error, ApiConnectionError) and error.status_code == 0
    assert "tiempo" in error.detail.lower()
    assert "pudo haberse registrado" in error.detail


def test_a_refused_connection_becomes_an_api_error_in_spanish():
    with pytest.raises(ApiError) as excinfo:
        measure(client_failing(httpx.ConnectError("refused")))

    assert "No se pudo contactar la API" in excinfo.value.detail
    assert "pudo haberse registrado" not in excinfo.value.detail


def test_a_read_only_timeout_does_not_claim_anything_was_stored():
    with pytest.raises(ApiError) as excinfo:
        client_failing(httpx.ReadTimeout("slow")).list_patterns()

    assert "tiempo" in excinfo.value.detail.lower()
    assert "registrado" not in excinfo.value.detail


def test_any_other_httpx_error_is_translated_too():
    with pytest.raises(ApiError) as excinfo:
        measure(client_failing(httpx.DecodingError("bad gzip")))

    assert "DecodingError" in excinfo.value.detail


def test_a_200_with_an_html_body_is_an_api_error_not_a_json_error():
    api = client_replying(lambda r: httpx.Response(200, text="<html>proxy</html>"))

    with pytest.raises(ApiError) as excinfo:
        measure(api)

    assert isinstance(excinfo.value, ApiConnectionError)
    assert "JSON" in excinfo.value.detail


def test_a_200_with_an_empty_body_is_an_api_error():
    api = client_replying(lambda r: httpx.Response(200, content=b""))

    with pytest.raises(ApiError) as excinfo:
        measure(api)

    assert "vacía" in excinfo.value.detail


def test_a_204_is_still_an_empty_success():
    assert measure(client_replying(lambda r: httpx.Response(204))) is None


def test_build_ficha_translates_transport_failures_too():
    with pytest.raises(ApiError) as excinfo:
        client_failing(httpx.ConnectError("refused")).build_ficha("J-1", {})

    assert excinfo.value.status_code == 0


def test_an_http_status_error_keeps_its_status_and_verbatim_detail():
    api = client_replying(lambda r: httpx.Response(409, json={"detail": "locked"}))

    with pytest.raises(ApiError) as excinfo:
        measure(api)

    assert (excinfo.value.status_code, excinfo.value.detail) == (409, "locked")
    assert not isinstance(excinfo.value, ApiConnectionError)


def test_describe_omits_the_status_when_there_was_no_http_reply():
    from ui.api_client import describe

    assert describe(ApiConnectionError("Sin respuesta")) == "Sin respuesta"
    assert describe(ApiError(500, "boom")) == "Error 500: boom"
    assert describe(ApiError(409, "locked"), "Carga rechazada") == "Carga rechazada (409): locked"
    assert describe(ApiConnectionError("Sin respuesta"), "Carga rechazada") == "Sin respuesta"


# --- bug 10: a FastAPI validation list --------------------------------------------------------


def test_a_422_validation_list_is_shown_with_the_field_name_and_message():
    body = {"detail": [{"type": "string_too_long", "loc": ["body", "inspection", "inspector_observations"],
                        "msg": "String should have at most 4000 characters", "input": "x" * 5000}]}
    api = client_replying(lambda r: httpx.Response(422, json=body))

    with pytest.raises(ApiError) as excinfo:
        api.build_ficha("J-1", {})

    assert excinfo.value.detail == "inspection.inspector_observations: String should have at most 4000 characters"


def test_several_validation_errors_are_joined_and_a_bare_body_loc_keeps_only_the_message():
    body = {"detail": [
        {"loc": ["body", "bbox_w"], "msg": "Input should be greater than 0"},
        {"loc": ["body"], "msg": "JSON decode error"},
        {"loc": ["query", "pattern_id"], "msg": "Field required"},
    ]}
    api = client_replying(lambda r: httpx.Response(422, json=body))

    with pytest.raises(ApiError) as excinfo:
        measure(api)

    assert excinfo.value.detail == (
        "bbox_w: Input should be greater than 0; JSON decode error; pattern_id: Field required"
    )


def test_a_string_detail_stays_verbatim_and_a_malformed_list_never_raises():
    verbatim = client_replying(lambda r: httpx.Response(422, json={"detail": "Captura rechazada"}))
    odd = client_replying(lambda r: httpx.Response(422, json={"detail": [1, {"msg": "m"}, {"loc": 3}]}))

    with pytest.raises(ApiError) as first:
        measure(verbatim)
    with pytest.raises(ApiError) as second:
        measure(odd)

    assert first.value.detail == "Captura rechazada"
    assert "m" in second.value.detail


# --- the pages show the failure instead of crashing --------------------------------------------

_DELEGATED = (
    "inspect_vgroove", "inspect_contaminant", "infer", "recovery_attempt", "recovery_manual",
    "create_pattern", "build_ficha",
)


class TransportApi(fk.FakeApi):
    """Fake API whose measurement calls go through a real client over a dead transport."""

    def __init__(self, exc: Exception = httpx.ReadTimeout("slow")):
        super().__init__()
        self.transport_down = True
        self._real = client_failing(exc)
        self.recovery = {"measurement_id": "M-2", "attempts": 1, "unlocked_manual": False,
                         "last_cause": None, "verdict": "APROBADO",
                         "measurement": dict(fk.VGROOVE_OK, measurement_id="M-3")}

    def recovery_attempt(self, measurement_id, **kwargs):
        if self.transport_down:
            return self._real.recovery_attempt(measurement_id, **kwargs)
        return self.recovery

    def recovery_manual(self, measurement_id, value):
        return self._real.recovery_manual(measurement_id, value)


def _delegate(name):
    parent = getattr(fk.FakeApi, name)

    def method(self, *args, **kwargs):
        if self.transport_down:
            return getattr(self._real, name)(*args, **kwargs)
        return parent(self, *args, **kwargs)

    return method


for _name in _DELEGATED:
    if _name not in TransportApi.__dict__:
        setattr(TransportApi, _name, _delegate(_name))


def errors(at) -> str:
    """The visible error text; it must never print a made-up HTTP status of 0."""
    text = "\n".join(e.value for e in at.error)
    assert "Error 0" not in text and "(0)" not in text
    return text


def test_a_timeout_measuring_the_v_groove_is_shown_and_the_page_survives():
    at = fk.upload_app(TransportApi(), step=2)
    at.session_state["_uploads"] = {"weld_uploader": PNG}
    at.run()

    fk.click(at, "btn_vgroove")

    assert not at.exception
    assert "tiempo" in errors(at).lower()
    assert at.session_state["ficha"]["measurements"] == {}


def test_a_dead_transport_running_yolo_on_the_weld_is_shown_and_the_page_survives():
    at = fk.upload_app(TransportApi(httpx.ConnectError("refused")), step=2)
    at.session_state["_uploads"] = {"weld_uploader": PNG}
    at.run()

    fk.click(at, "btn_weld")

    assert not at.exception
    assert "No se pudo contactar la API" in errors(at)
    assert "weld_inference" not in at.session_state["ficha"]["auto_data"]


def test_measuring_works_again_once_the_transport_is_back():
    api = TransportApi()
    at = fk.upload_app(api, step=2)
    at.session_state["_uploads"] = {"weld_uploader": PNG}
    at.run()
    fk.click(at, "btn_vgroove")

    api.transport_down = False
    fk.click(at, "btn_vgroove")

    assert at.session_state["ficha"]["measurements"]["vgroove"]["verdict"] == "APROBADO"
    assert not at.error


def test_a_timeout_on_the_surface_panel_is_shown_for_both_buttons():
    api = TransportApi()
    api.patterns = [{"id": "P-1", "material": "A36", "lote": "L-1", "capture_date": None}]
    at = fk.upload_app(api, step=1)
    at.session_state["_uploads"] = {"surf_uploader": PNG}
    at.run()

    fk.click(at, "btn_contaminant")
    assert not at.exception and "tiempo" in errors(at).lower()
    fk.click(at, "btn_surface")

    assert not at.exception and "tiempo" in errors(at).lower()


def test_a_timeout_in_a_guided_recapture_is_shown_and_the_attempt_can_be_repeated():
    api = TransportApi()
    at = fk.upload_app(api, step=3, measurements={"vgroove": fk.VGROOVE_NO_MEDIBLE}, joint_id="J-1")
    at.session_state["_uploads"] = {"retry_M-2": PNG}
    at.run()

    fk.click(at, "retry_btn_M-2")
    assert not at.exception and "pudo haberse registrado" in errors(at)
    assert at.session_state["ficha"]["recovery"] == {}

    api.transport_down = False
    fk.click(at, "retry_btn_M-2")

    assert at.session_state["ficha"]["measurements"]["vgroove"]["measurement_id"] == "M-3"


def test_a_timeout_in_the_manual_entry_is_shown_and_the_page_survives():
    at = fk.upload_app(
        TransportApi(), step=3, measurements={"vgroove": fk.VGROOVE_NO_MEDIBLE}, joint_id="J-1",
        recovery={"M-2": {"attempts": 3, "unlocked_manual": True, "last_cause": "x"}},
    ).run()

    [b for b in at.button if b.label == "Registrar medición manual"][0].click()
    at.run()

    assert not at.exception and "tiempo" in errors(at).lower()


def test_a_dead_transport_building_the_pdf_is_shown_without_a_download():
    at = fk.upload_app(TransportApi(), step=4, measurements={"vgroove": fk.VGROOVE_OK}, joint_id="J-1").run()

    fk.click(at, "build_ficha")

    assert not at.exception and "tiempo" in errors(at).lower()
    assert not at.get("download_button")
