"""Regressions found reviewing the ficha context: odd numbers, dropped advice, "Ninguna"."""

from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from api.schemas.ficha import FichaContext
from api.schemas.inference import Detection
from api.services import ficha_service
from modules.preweld_advisor import rules
from tests.unit.test_ficha_context import JOINT_ID, RECOMMENDATION, by_letter, view

pytestmark = pytest.mark.unit

ADVICE = [
    {"code": "P", "severity": "info", "text": "Conservar electrodos secos.",
     "confidence": "secundario", "source_ids": []},
    {"code": "Q", "severity": "critico", "text": "Desengrasar antes de amolar.",
     "confidence": "secundario", "source_ids": []},
]


def _with_advice():
    result = copy.deepcopy(RECOMMENDATION)
    result["process_advice"] = ADVICE
    result["primary"]["preheat"]["interpass_max_c"].update(maximum=230.0, reason=None)
    return FichaContext.model_validate({"advisor": result})


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_a_box_with_a_non_finite_coordinate_is_rejected(bad):
    with pytest.raises(ValidationError):
        Detection(class_id=0, class_name="x", confidence=0.5, bbox=(bad, 0, 1, 1))


@pytest.mark.parametrize("field", ["image_width", "image_height"])
@pytest.mark.parametrize("bad", [-1, 10**400])
def test_an_absurd_image_size_is_rejected(field, bad):
    run = {"model": "weld", "backend": "onnx", "image_width": 10, "image_height": 10}
    with pytest.raises(ValidationError):
        FichaContext.model_validate({"inferences": [{**run, field: bad}]})


def test_the_process_advice_is_kept_most_severe_first():
    advice = view(_with_advice()).advisor.process_advice

    assert [(item.severity, item.text) for item in advice] == [
        ("Crítico", "Desengrasar antes de amolar."),
        ("Información", "Conservar electrodos secos."),
    ]


def test_the_interpass_limit_is_listed():
    lines = {line.label: line.value for line in view(_with_advice()).advisor.lines}

    assert lines["Temperatura máxima entre pasadas"] == "≤ 230 °C"


def test_the_process_advice_reaches_the_document():
    html = ficha_service.render_html(
        ficha_service.build_ficha([], joint_id=JOINT_ID, context=_with_advice())
    )

    assert "Desengrasar antes de amolar." in html


def test_none_is_an_answer_the_inspector_may_give():
    context = FichaContext.model_validate(
        {"inspection": {"imperfection_location": "Ninguna", "test_devices": "Ninguno",
                        "inspector_observations": "Ninguna"}}
    )
    rows = by_letter(view(context))

    assert rows["i"].recorded and "Ninguna" in rows["i"].value
    assert rows["k"].recorded and rows["k"].value == "Ninguno"
    assert "Observaciones: Ninguna" in rows["l"].value


def test_an_integer_too_large_for_a_float_is_a_validation_error():
    with pytest.raises(ValueError, match="finito"):
        rules._number(10**400, "El espesor")
