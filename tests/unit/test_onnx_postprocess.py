"""ONNX pre/post-processing must mirror Ultralytics exactly (task 3b.3).

Spec: `onnx-inference` — "ONNX Runtime Serving".
Design: "ONNX" — letterbox 640, /255, NCHW, NMS at the same conf/iou.

These are pure-array tests: no ONNX Runtime, no weights, no model. They pin the
geometry and the NMS semantics, which is where an ONNX re-implementation of a
framework's post-processing actually goes wrong. Whether the numbers agree with
the real network is the parity suite's job (`tests/parity`).
"""

from __future__ import annotations

import numpy as np
import pytest

from api.services import onnx_service as svc
from api.services.model_catalog import IMAGE_SIZE

pytestmark = pytest.mark.unit


def _raw(boxes_xywh, scores, class_count=6):
    """Build a `(1, 4 + nc, N)` YOLOv8 head output from explicit boxes."""
    count = len(boxes_xywh)
    raw = np.zeros((1, 4 + class_count, count), dtype=np.float32)
    for index, ((cx, cy, w, h), (class_id, score)) in enumerate(zip(boxes_xywh, scores)):
        raw[0, :4, index] = (cx, cy, w, h)
        raw[0, 4 + class_id, index] = score
    return raw


NAMES = {0: "a", 1: "b", 2: "c", 3: "d", 4: "e", 5: "f"}


# --- letterbox ------------------------------------------------------------


def test_letterbox_pads_to_a_square_with_the_ultralytics_fill_colour():
    image = np.zeros((100, 200, 3), dtype=np.uint8)

    padded, ratio, (dw, dh) = svc.letterbox(image)

    assert padded.shape == (IMAGE_SIZE, IMAGE_SIZE, 3)
    assert ratio == pytest.approx(IMAGE_SIZE / 200)
    # 200x100 scales to 640x320, so 160 px of fill above and below.
    assert (dw, dh) == pytest.approx((0.0, 160.0))
    assert tuple(padded[0, 0]) == (114, 114, 114)


def test_letterbox_scales_up_a_small_image_like_ultralytics_scaleup_default():
    padded, ratio, _ = svc.letterbox(np.zeros((64, 64, 3), dtype=np.uint8))

    assert ratio == pytest.approx(10.0)
    assert padded.shape == (IMAGE_SIZE, IMAGE_SIZE, 3)


def test_preprocess_emits_normalised_rgb_nchw():
    image = np.zeros((640, 640, 3), dtype=np.uint8)
    image[..., 2] = 255  # pure red in BGR

    tensor, _, _ = svc.preprocess(image)

    assert tensor.shape == (1, 3, IMAGE_SIZE, IMAGE_SIZE)
    assert tensor.dtype == np.float32
    assert tensor.max() <= 1.0 and tensor.min() >= 0.0
    # Channel 0 is R after the BGR->RGB swap, so it carries the 255.
    assert tensor[0, 0].max() == pytest.approx(1.0)
    assert tensor[0, 2].max() == pytest.approx(0.0)


# --- NMS ------------------------------------------------------------------


def test_nms_drops_the_weaker_of_two_overlapping_same_class_boxes():
    raw = _raw([(100, 100, 50, 50), (104, 104, 50, 50)], [(1, 0.9), (1, 0.6)])

    detections = svc.decode(raw, ratio=1.0, pad=(0.0, 0.0), shape=(640, 640), names=NAMES)

    assert [d.confidence for d in detections] == [pytest.approx(0.9)]


def test_nms_is_per_class_so_an_overlapping_other_class_survives():
    raw = _raw([(100, 100, 50, 50), (104, 104, 50, 50)], [(1, 0.9), (2, 0.6)])

    detections = svc.decode(raw, ratio=1.0, pad=(0.0, 0.0), shape=(640, 640), names=NAMES)

    assert {d.class_name for d in detections} == {"b", "c"}


def test_boxes_below_the_confidence_threshold_are_dropped():
    raw = _raw([(100, 100, 50, 50)], [(0, 0.24)])

    assert svc.decode(raw, 1.0, (0.0, 0.0), (640, 640), NAMES) == []


def test_detections_come_back_sorted_by_descending_confidence():
    raw = _raw(
        [(50, 50, 20, 20), (300, 300, 20, 20), (500, 500, 20, 20)],
        [(0, 0.4), (1, 0.95), (2, 0.7)],
    )

    detections = svc.decode(raw, 1.0, (0.0, 0.0), (640, 640), NAMES)

    assert [round(d.confidence, 2) for d in detections] == [0.95, 0.7, 0.4]


def test_max_detections_caps_the_result():
    raw = _raw([(40 * i + 20, 20, 10, 10) for i in range(6)], [(0, 0.9)] * 6)

    detections = svc.decode(raw, 1.0, (0.0, 0.0), (640, 640), NAMES, max_detections=3)

    assert len(detections) == 3


# --- coordinate mapping ---------------------------------------------------


def test_boxes_are_unletterboxed_back_into_original_image_coordinates():
    # A 200x100 source letterboxes with ratio 3.2 and 160 px of vertical pad.
    raw = _raw([(320.0, 320.0, 64.0, 64.0)], [(0, 0.9)])

    (detection,) = svc.decode(raw, ratio=3.2, pad=(0.0, 160.0), shape=(100, 200), names=NAMES)

    x1, y1, x2, y2 = detection.bbox
    assert (x1, x2) == pytest.approx((90.0, 110.0))
    assert (y1, y2) == pytest.approx((40.0, 60.0))


def test_boxes_are_clipped_to_the_image_bounds():
    raw = _raw([(10.0, 10.0, 80.0, 80.0)], [(0, 0.9)])

    (detection,) = svc.decode(raw, 1.0, (0.0, 0.0), (640, 640), NAMES)

    assert detection.bbox[0] == 0.0 and detection.bbox[1] == 0.0


def test_class_names_come_from_the_model_metadata_not_a_hard_coded_list():
    raw = _raw([(100, 100, 20, 20)], [(4, 0.8)])

    (detection,) = svc.decode(raw, 1.0, (0.0, 0.0), (640, 640), {4: "Porosity"})

    assert (detection.class_id, detection.class_name) == (4, "Porosity")
