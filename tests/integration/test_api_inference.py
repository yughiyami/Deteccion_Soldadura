"""`POST /inference/surface` and `POST /inference/weld` route contract.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".

Slice 3a froze the ROUTE and SCHEMA contract behind a placeholder service.
Slice 3b swapped `api.dependencies.get_inference_service` for the real
ONNX-backed router without touching a single route signature — the override
test at the bottom is what proves that.

ONE assertion changed in 3b: the envelope now reports ``backend == "onnx"``
instead of ``"placeholder"``, because the default provider really does run ONNX
Runtime against `models/*.onnx` now. The response SHAPE is unchanged, so no
client contract moved. Detections are asserted only as "a well-formed list":
what the network actually finds is the parity suite's business, not this
module's.
"""

from __future__ import annotations

import numpy as np
import pytest

from api.dependencies import get_inference_service
from api.schemas.inference import Detection, InferenceResponse
from tests.integration.conftest import upload

pytestmark = pytest.mark.integration

MODELS = ["surface", "weld"]


@pytest.fixture
def image():
    return np.full((64, 64, 3), 120, dtype=np.uint8)


@pytest.mark.parametrize("model", MODELS)
def test_valid_image_returns_the_detection_envelope(client, image, model) -> None:
    response = client.post(f"/inference/{model}", files=upload(image))

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == model
    assert body["image_width"] == 64 and body["image_height"] == 64
    assert isinstance(body["detections"], list)
    # Slice 3a reported "placeholder" here; the real backend is ONNX Runtime.
    assert body["backend"] == "onnx"
    for detection in body["detections"]:
        Detection.model_validate(detection)


@pytest.mark.parametrize("model", MODELS)
def test_missing_file_is_a_422(client, model) -> None:
    assert client.post(f"/inference/{model}").status_code == 422


@pytest.mark.parametrize("model", MODELS)
def test_undecodable_upload_is_a_422(client, model) -> None:
    files = {"file": ("broken.png", b"not-an-image", "image/png")}

    response = client.post(f"/inference/{model}", files=files)

    assert response.status_code == 422
    assert "image" in response.json()["detail"].lower()


def test_unknown_model_name_is_a_404(client, image) -> None:
    assert client.post("/inference/nope", files=upload(image)).status_code == 404


def test_slice_3b_can_swap_the_service_without_touching_the_route(
    api_app, client, image
) -> None:
    """The whole point of the placeholder: one dependency override is enough."""

    class FakeOnnxService:
        backend = "onnx"

        def predict(self, model, image_bgr):
            return [
                Detection(
                    class_id=3,
                    class_name="porosity",
                    confidence=0.91,
                    bbox=(1.0, 2.0, 30.0, 40.0),
                )
            ]

    api_app.dependency_overrides[get_inference_service] = FakeOnnxService

    body = client.post("/inference/weld", files=upload(image)).json()

    assert body["backend"] == "onnx"
    assert body["detections"][0]["class_name"] == "porosity"
    assert body["detections"][0]["bbox"] == [1.0, 2.0, 30.0, 40.0]
    # Response still validates against the frozen schema.
    InferenceResponse.model_validate(body)


# --- Slice 3b: backend routing over the wire ------------------------------


def test_a_per_model_pt_override_is_reported_per_model(api_app, client, image, monkeypatch):
    """`INFERENCE_BACKEND_SURFACE=pt` must not relabel the weld response."""
    from api.services import torch_service
    from api.services.inference_service import build_inference_service

    monkeypatch.setattr(
        torch_service.TorchInferenceService, "predict", lambda self, model, img: []
    )
    router = build_inference_service(env={"INFERENCE_BACKEND_SURFACE": "pt"})
    api_app.dependency_overrides[get_inference_service] = lambda: router

    assert client.post("/inference/surface", files=upload(image)).json()["backend"] == "pt"
    assert client.post("/inference/weld", files=upload(image)).json()["backend"] == "onnx"


def test_a_missing_export_is_a_503_and_not_a_silent_pt_fallback(
    api_app, client, image, monkeypatch
):
    from api.services.inference_service import build_inference_service
    from api.services.model_catalog import ModelNotAvailableError

    def missing(model):
        raise ModelNotAvailableError("no ONNX export for 'weld'")

    monkeypatch.setattr("api.services.onnx_service.load_model", missing)
    api_app.dependency_overrides[get_inference_service] = lambda: build_inference_service(
        env={}
    )

    response = client.post("/inference/weld", files=upload(image))

    assert response.status_code == 503
    assert "onnx" in response.json()["detail"].lower()


# --- provenance ---------------------------------------------------------------------


@pytest.mark.parametrize("model,file_name", [("weld", "welding_model.onnx"), ("surface", "surface_model.onnx")])
def test_the_response_carries_the_provenance_of_the_run(client, image, model, file_name) -> None:
    import hashlib

    from api.services import model_catalog, provenance

    files = upload(image)
    payload = files["file"][1]

    body = client.post(f"/inference/{model}", files=files).json()

    record = body["provenance"]
    assert record["model_name"] == file_name
    assert record["backend"] == "onnx"
    assert record["model_sha256"] == hashlib.sha256(
        model_catalog.onnx_path(model).read_bytes()
    ).hexdigest()
    assert record["confidence_threshold"] == model_catalog.DEFAULT_CONF_THRESHOLD
    assert record["iou_threshold"] == model_catalog.DEFAULT_IOU_THRESHOLD
    assert record["image_sha256"] == hashlib.sha256(payload).hexdigest()
    assert record["app_version"] == provenance.APP_VERSION


def test_only_the_surface_route_reports_the_colour_filter_status(client, image) -> None:
    surface = client.post("/inference/surface", files=upload(image)).json()["provenance"]
    weld = client.post("/inference/weld", files=upload(image)).json()["provenance"]

    assert surface["colour_filter_status"] == "sin calibrar con fotos reales"
    assert weld["colour_filter_status"] is None


def test_provenance_survives_a_service_that_exposes_nothing_but_the_seam(
    api_app, client, image
) -> None:
    class Bare:
        backend = "placeholder"

        def predict(self, model, image_bgr):
            return []

    api_app.dependency_overrides[get_inference_service] = Bare

    record = client.post("/inference/weld", files=upload(image)).json()["provenance"]

    assert record["backend"] == "placeholder"
    assert record["model_sha256"] is None
    assert record["confidence_threshold"] is None
    assert len(record["image_sha256"]) == 64
