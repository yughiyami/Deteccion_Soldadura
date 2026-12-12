"""Colour annotation of stain-like detections on `POST /inference/surface`.

The YOLO class, confidence, bbox and detection count are never altered: colour
annotates through `color_analysis`, it does not silently override the model.
"""

from __future__ import annotations

import time

import numpy as np
import pytest

from api.dependencies import get_inference_service
from api.schemas.inference import ColorMetrics, Detection, InferenceResponse
from api.services import stain_service
from modules.stain_color import analysis as analysis_module
from modules.stain_color import analyze
from tests.integration.conftest import upload
from tests.unit.fixtures import stain_color as fx

pytestmark = pytest.mark.integration

BOX_A = fx.BOX  # (110, 70, 210, 170)
BOX_B = (10.0, 10.0, 60.0, 60.0)


def _det(class_name, bbox=BOX_A, class_id=0, confidence=0.9):
    return Detection(
        class_id=class_id,
        class_name=class_name,
        confidence=confidence,
        bbox=tuple(float(v) for v in bbox),
    )


class StubService:
    backend = "onnx"

    def __init__(self, detections):
        self._detections = detections
        self.calls = []

    def predict(self, model, image):
        self.calls.append(model)
        return list(self._detections)


def _post(api_app, client, image, detections, model="surface"):
    api_app.dependency_overrides[get_inference_service] = lambda: StubService(
        detections
    )
    response = client.post(f"/inference/{model}", files=upload(image))
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def rust_image():
    return fx.scene(stain_bgr=fx.ORANGE_RUST_BGR)


@pytest.fixture
def oil_image():
    return fx.scene(stain_bgr=fx.DARK_OIL_BGR)


def test_oil_spot_over_rust_colour_is_contradicted(api_app, client, rust_image):
    body = _post(api_app, client, rust_image, [_det("Oil_spot")])

    analysis = body["detections"][0]["color_analysis"]
    assert analysis["verdict"] == "OXIDO"
    assert analysis["agreement"] == "CONTRADICHO"
    assert analysis["metrics"]["rust_fraction"] >= 0.9
    InferenceResponse.model_validate(body)


def test_oil_spot_over_dark_stain_is_consistent_not_confirmed_with_the_magnetite_caveat(
    api_app, client, oil_image
):
    body = _post(api_app, client, oil_image, [_det("Oil_spot")])

    analysis = body["detections"][0]["color_analysis"]
    assert analysis["verdict"] == "ACEITE"
    assert analysis["pattern"] == "oscuro"
    assert analysis["agreement"] == "CONSISTENTE"
    assert "magnetita" in analysis["caveat"].lower()


@pytest.mark.parametrize("class_name", ["Water_spot", "Silk_spot"])
def test_other_stain_class_with_a_colour_verdict_is_reclassified(
    api_app, client, rust_image, class_name
):
    body = _post(api_app, client, rust_image, [_det(class_name)])

    analysis = body["detections"][0]["color_analysis"]
    assert analysis["verdict"] == "OXIDO"
    assert analysis["agreement"] == "RECLASIFICADO"


def test_inconclusive_colour_is_not_verified_and_explains_why(api_app, client):
    body = _post(api_app, client, fx.scene(), [_det("Oil_spot"), _det("Water_spot")])

    for detection in body["detections"]:
        analysis = detection["color_analysis"]
        assert analysis["verdict"] == "NO CONCLUYENTE"
        assert analysis["agreement"] == "NO VERIFICADO"
        assert analysis["cause"]


def test_greyscale_upload_is_never_guessed(api_app, client):
    image = fx.scene(base=fx.GREY_BGR, stain_bgr=(60, 60, 60))

    body = _post(api_app, client, image, [_det("Oil_spot")])

    analysis = body["detections"][0]["color_analysis"]
    assert analysis["verdict"] == "NO CONCLUYENTE"
    assert "color" in analysis["cause"].lower()


@pytest.mark.parametrize(
    "class_name", ["Punching", "Weld_line", "Crescent_gap", "Rolled_pit", "Crease", "Waist_folding"]
)
def test_non_stain_classes_get_no_colour_analysis(api_app, client, rust_image, class_name):
    body = _post(api_app, client, rust_image, [_det(class_name)])

    assert body["detections"][0]["color_analysis"] is None


def test_yolo_fields_and_detection_count_are_never_altered(api_app, client, rust_image):
    detections = [
        _det("Oil_spot", BOX_A, class_id=4, confidence=0.81),
        _det("Water_spot", BOX_B, class_id=3, confidence=0.42),
        _det("Crease", (230, 150, 300, 220), class_id=8, confidence=0.33),
        _det("Inclusion", (-30, -30, 5000, 5000), class_id=6, confidence=0.55),
        _det("Oil_spot", (50, 50, 50, 50), class_id=4, confidence=0.12),  # degenerate
    ]

    body = _post(api_app, client, rust_image, detections)

    assert len(body["detections"]) == len(detections)
    for sent, got in zip(detections, body["detections"]):
        assert got["class_id"] == sent.class_id
        assert got["class_name"] == sent.class_name
        assert got["confidence"] == sent.confidence
        assert got["bbox"] == list(sent.bbox)
    # The degenerate box is annotated as inconclusive, not dropped.
    assert body["detections"][4]["color_analysis"]["verdict"] == "NO CONCLUYENTE"


def test_sibling_detections_are_excluded_from_the_steel_reference(
    api_app, client, oil_image
):
    left, right = (60, 30, 110, 200), (210, 30, 260, 200)
    fx.paint(oil_image, left, fx.DARK_OIL_BGR, seed=21)
    fx.paint(oil_image, right, fx.DARK_OIL_BGR, seed=22)
    detections = [_det("Oil_spot", BOX_A), _det("Oil_spot", left), _det("Oil_spot", right)]

    body = _post(api_app, client, oil_image, detections)

    assert body["detections"][0]["color_analysis"]["verdict"] == "ACEITE"


def test_weld_route_is_untouched_and_runs_no_colour_analysis(
    api_app, client, rust_image, monkeypatch
):
    def boom(*args, **kwargs):
        raise AssertionError("weld must not reach the colour filter")

    monkeypatch.setattr(stain_service, "annotate", boom)

    body = _post(api_app, client, rust_image, [_det("Oil_spot")], model="weld")

    assert body["model"] == "weld"
    assert body["detections"][0]["color_analysis"] is None
    assert body["detections"][0]["class_name"] == "Oil_spot"


def test_no_detections_is_an_empty_list(api_app, client, rust_image):
    assert _post(api_app, client, rust_image, [])["detections"] == []


def test_a_colour_filter_failure_does_not_lose_the_detections(
    api_app, client, rust_image, monkeypatch
):
    def boom(*args, **kwargs):
        raise RuntimeError("opencv exploded")

    monkeypatch.setattr(stain_service, "analyze", boom)

    body = _post(api_app, client, rust_image, [_det("Oil_spot")])

    assert len(body["detections"]) == 1
    assert body["detections"][0]["class_name"] == "Oil_spot"
    assert body["detections"][0]["color_analysis"] is None


def test_stain_classes_constant_matches_the_brief():
    assert stain_service.STAIN_CLASSES == frozenset(
        {"Water_spot", "Oil_spot", "Silk_spot"}
    )


def test_inclusions_are_dark_by_nature_so_colour_never_judges_them():
    assert "Inclusion" not in stain_service.STAIN_CLASSES


def test_colour_can_never_confirm_oil_and_the_word_is_gone_from_the_contract():
    assert not hasattr(stain_service, "AGREEMENT_CONFIRMED")
    assert stain_service.agreement_for("Oil_spot", "ACEITE") == "CONSISTENTE"
    assert stain_service.agreement_for("Oil_spot", "OXIDO") == "CONTRADICHO"
    assert stain_service.agreement_for("Water_spot", "ACEITE") == "RECLASIFICADO"
    assert stain_service.agreement_for("Oil_spot", "NO CONCLUYENTE") == "NO VERIFICADO"


def test_detection_schema_stays_backward_compatible():
    detection = Detection(class_id=1, class_name="x", confidence=0.5, bbox=(0, 0, 1, 1))

    assert detection.color_analysis is None
    assert "color_analysis" in detection.model_dump()


# --- Performance and equivalence on a 12 MP frame ------------------------------


def _twelve_megapixel_frame():
    rng = np.random.default_rng(11)
    image = rng.integers(130, 150, (3000, 4000, 3), dtype=np.uint8)
    image[..., 0] -= 10  # cool cast: the frame carries colour
    return image


def _thirty_detections(image):
    detections = []
    for index in range(30):
        x1, y1 = 100 + (index % 10) * 330, 100 + (index // 10) * 900
        box = (x1, y1, x1 + 200, y1 + 200)
        colour = (30, 90, 180) if index % 2 else (50, 53, 56)
        image[box[1] : box[3], box[0] : box[2]] = colour
        detections.append(_det("Oil_spot" if index % 3 else "Water_spot", box))
    return detections


def test_thirty_detections_on_a_twelve_megapixel_frame_annotate_quickly():
    image = _twelve_megapixel_frame()
    detections = _thirty_detections(image)

    started = time.perf_counter()
    annotated = stain_service.annotate(image, detections)
    elapsed = time.perf_counter() - started

    assert elapsed < 3.0, f"{elapsed:.2f} s"
    assert all(d.color_analysis is not None for d in annotated)


def test_image_wide_statistic_is_computed_once_per_request(monkeypatch):
    image = _twelve_megapixel_frame()
    detections = _thirty_detections(image)
    calls = []
    original = analysis_module.image_color_spread
    counting = lambda *a, **k: calls.append(1) or original(*a, **k)  # noqa: E731
    monkeypatch.setattr(analysis_module, "image_color_spread", counting)
    monkeypatch.setattr(stain_service, "image_color_spread", counting)

    stain_service.annotate(image, detections)

    assert len(calls) == 1


def test_annotation_matches_the_unoptimised_per_detection_path():
    image = _twelve_megapixel_frame()
    detections = _thirty_detections(image)

    annotated = stain_service.annotate(image, detections)

    for index, detection in enumerate(detections):
        others = [d.bbox for i, d in enumerate(detections) if i != index]
        alone = analyze(image, detection.bbox, exclude_boxes=others)
        got = annotated[index].color_analysis
        assert got.verdict == alone.verdict
        assert got.cause == alone.cause
        assert got.pattern == alone.pattern
        assert got.metrics.model_dump() == ColorMetrics(**alone.to_dict()["metrics"]).model_dump()
