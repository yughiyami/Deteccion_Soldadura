"""ONNX-vs-`.pt` parity (tasks 3b.6, 3b.8).

Spec: `onnx-inference` — "ONNX-vs-.pt Parity Requirement", both scenarios.
Design: ADR "Parity tolerance" — same detection set at IoU >= 0.5,
score delta <= 0.02, box-corner delta <= 2 px, on a fixed 30-image set.

WHAT "FAILS EXPLICITLY" MEANS HERE
----------------------------------
Every divergence is an assertion failure with the image id, the class, and the
measured number in the message. There is no `try`/`except` around an inference
call, no tolerance widened "for flakiness", no comparison skipped because one
side returned nothing, and no automatic fallback to `.pt` on mismatch — a
mismatch is a human's decision to make (see `INFERENCE_BACKEND`, task 3b.4).

The suite skips only when the ENVIRONMENT cannot run it at all (no
`onnxruntime`, no `ultralytics`, no weights on disk). A skip says "not run"; it
never says "passed".

Baseline: this runs against the CURRENT, pre-retraining weights. Slice 5 re-runs
it unchanged against the retrained exports (task 5.7).
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import pytest

from api.schemas.inference import Detection
from api.services.model_catalog import MODELS, onnx_path, torch_path
from tests.parity.images import PARITY_SET_SIZE, ParityImage, parity_set

pytestmark = pytest.mark.parity

# --- tolerances (design ADR "Parity tolerance") ---------------------------

MIN_IOU = 0.5
MAX_SCORE_DELTA = 0.02
MAX_CORNER_DELTA_PX = 2.0


def _iou(a: Sequence[float], b: Sequence[float]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    overlap = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    union = area_a + area_b - overlap
    return overlap / union if union > 0 else 0.0


def _describe(detection: Detection) -> str:
    box = ", ".join(f"{value:.1f}" for value in detection.bbox)
    return f"{detection.class_name}@{detection.confidence:.3f} [{box}]"


@pytest.fixture(scope="session")
def backends():
    """Both engines, built once for the whole session."""
    pytest.importorskip("onnxruntime", reason="parity needs ONNX Runtime")
    pytest.importorskip("ultralytics", reason="parity needs the .pt reference engine")

    from api.services.onnx_service import OnnxInferenceService
    from api.services.torch_service import TorchInferenceService

    for model in MODELS:
        for path in (torch_path(model), onnx_path(model)):
            if not path.exists():
                pytest.skip(f"missing {path}; run `python scripts/export_onnx.py`")

    return OnnxInferenceService(), TorchInferenceService()


@pytest.fixture(scope="session")
def predictions(backends) -> Dict[str, List[Tuple[ParityImage, List[Detection], List[Detection]]]]:
    """`.pt` and ONNX detections for every image of both parity sets."""
    onnx_service, torch_service = backends
    results: Dict[str, list] = {}
    for model in MODELS:
        rows = []
        for item in parity_set(model):
            image = item.load()
            rows.append(
                (
                    item,
                    torch_service.predict(model, image),
                    onnx_service.predict(model, image),
                )
            )
        results[model] = rows
    return results


# --- the parity set itself ------------------------------------------------


@pytest.mark.parametrize("model", MODELS)
def test_the_parity_set_is_exactly_thirty_fixed_images(model):
    items = parity_set(model)

    assert len(items) == PARITY_SET_SIZE
    assert len({item.identifier for item in items}) == PARITY_SET_SIZE
    # Deterministic: same order, same crops, every run.
    assert [i.identifier for i in parity_set(model)] == [i.identifier for i in items]


@pytest.mark.parametrize("model", MODELS)
def test_the_parity_set_is_not_vacuous(model, predictions):
    """Two empty detection lists agree perfectly and prove nothing."""
    total = sum(len(reference) for _, reference, _ in predictions[model])

    assert total > 0, (
        f"the {model} parity set produced zero .pt detections; the comparison "
        "below would pass without comparing anything"
    )


# --- the parity comparison ------------------------------------------------


def compare(
    identifier: str,
    reference: Sequence[Detection],
    candidate: Sequence[Detection],
    worst: Dict[str, float],
) -> List[str]:
    """Every way ``candidate`` may differ from ``reference``, as messages.

    Greedy same-class best-IoU matching, each candidate consumed at most once.
    A `.pt` detection with no counterpart, an extra ONNX detection, and any
    out-of-tolerance number all produce a message — an empty list is the only
    way to pass.
    """
    failures: List[str] = []
    remaining = list(enumerate(candidate))
    for detection in reference:
        same_class = [
            (index, other)
            for index, other in remaining
            if other.class_id == detection.class_id
        ]
        if not same_class:
            failures.append(
                f"{identifier}: .pt found {_describe(detection)} "
                "but ONNX reported no detection of that class"
            )
            continue

        index, best = max(same_class, key=lambda pair: _iou(detection.bbox, pair[1].bbox))
        iou = _iou(detection.bbox, best.bbox)
        score_delta = abs(detection.confidence - best.confidence)
        corner_delta = max(abs(a - b) for a, b in zip(detection.bbox, best.bbox))
        worst["iou"] = min(worst["iou"], iou)
        worst["score"] = max(worst["score"], score_delta)
        worst["corner"] = max(worst["corner"], corner_delta)

        if iou < MIN_IOU:
            failures.append(
                f"{identifier}: IoU {iou:.3f} < {MIN_IOU} for "
                f".pt {_describe(detection)} vs ONNX {_describe(best)}"
            )
            continue
        remaining.remove((index, best))
        if score_delta > MAX_SCORE_DELTA:
            failures.append(
                f"{identifier}: score delta {score_delta:.4f} > "
                f"{MAX_SCORE_DELTA} for .pt {_describe(detection)} vs "
                f"ONNX {_describe(best)}"
            )
        if corner_delta > MAX_CORNER_DELTA_PX:
            failures.append(
                f"{identifier}: box-corner delta {corner_delta:.2f}px > "
                f"{MAX_CORNER_DELTA_PX}px for .pt {_describe(detection)} vs "
                f"ONNX {_describe(best)}"
            )

    for _, extra in remaining:
        failures.append(
            f"{identifier}: ONNX reported {_describe(extra)} with no "
            "matching .pt detection"
        )
    return failures


@pytest.mark.parametrize("model", MODELS)
def test_onnx_matches_pt_within_tolerance(model, predictions):
    failures: List[str] = []
    worst = {"iou": 1.0, "score": 0.0, "corner": 0.0}

    for item, reference, candidate in predictions[model]:
        failures.extend(compare(item.identifier, reference, candidate, worst))

    print(
        f"\n[parity:{model}] {PARITY_SET_SIZE} images, "
        f"{sum(len(r) for _, r, _ in predictions[model])} .pt detections | "
        f"worst IoU {worst['iou']:.6f}, worst score delta {worst['score']:.3e}, "
        f"worst corner delta {worst['corner']:.3e}px"
    )
    assert not failures, "\n".join([f"{len(failures)} parity failure(s):", *failures])


# --- the harness must be able to fail -------------------------------------


def _detection(**overrides) -> Detection:
    fields = {
        "class_id": 1,
        "class_name": "Crack",
        "confidence": 0.80,
        "bbox": (10.0, 10.0, 50.0, 50.0),
    }
    fields.update(overrides)
    return Detection(**fields)


@pytest.mark.parametrize(
    "candidate, expected",
    [
        pytest.param([], "no detection of that class", id="missing-detection"),
        pytest.param(
            [_detection(), _detection(bbox=(200.0, 200.0, 240.0, 240.0))],
            "no matching .pt detection",
            id="extra-detection",
        ),
        pytest.param(
            [_detection(confidence=0.83)], "score delta", id="score-out-of-tolerance"
        ),
        pytest.param(
            [_detection(bbox=(13.0, 10.0, 50.0, 50.0))],
            "box-corner delta",
            id="corner-out-of-tolerance",
        ),
        pytest.param(
            [_detection(bbox=(45.0, 45.0, 90.0, 90.0))], "IoU", id="iou-below-floor"
        ),
        pytest.param(
            [_detection(class_id=2, class_name="Porosity")],
            "no detection of that class",
            id="class-mismatch",
        ),
    ],
)
def test_the_comparison_reports_every_kind_of_divergence(candidate, expected):
    """Guards the guard: a comparator that never fails proves nothing."""
    worst = {"iou": 1.0, "score": 0.0, "corner": 0.0}

    failures = compare("synthetic", [_detection()], candidate, worst)

    assert failures, f"expected a '{expected}' failure, got a clean pass"
    assert any(expected in message for message in failures), failures


def test_the_comparison_passes_within_tolerance():
    worst = {"iou": 1.0, "score": 0.0, "corner": 0.0}
    near = _detection(confidence=0.815, bbox=(11.5, 10.0, 50.0, 51.0))

    assert compare("synthetic", [_detection()], [near], worst) == []
