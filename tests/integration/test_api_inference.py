"""`POST /inference/surface` and `POST /inference/weld` route contract.

Spec: `inspection-api` — "Surface YOLO Endpoint", "Weld YOLO Endpoint".

Slice 3a freezes the ROUTE and SCHEMA contract; the service behind it is a
placeholder. Slice 3b swaps `api.dependencies.get_inference_service` for the
real ONNX-backed implementation and MUST NOT need to touch these signatures —
the override test below is what proves that.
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
    # The placeholder is explicit about itself; Slice 3b reports "onnx".
    assert body["backend"] == "placeholder"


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
