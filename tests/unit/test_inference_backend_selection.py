"""`INFERENCE_BACKEND` selects the `.pt` fallback — MANUALLY (task 3b.4).

Spec: `onnx-inference` — ".pt Fallback Retention", scenario "ONNX parity check
fails for a model".

The load-bearing assertion in this module is the negative one: a broken ONNX
model does NOT cause a silent switch to `.pt`. Judgment Day settled that an
automatic swap-on-failure would mask the divergence the parity suite exists to
find, so the ONLY way to move a model onto `.pt` is an operator setting an
environment variable after reading a parity failure.
"""

from __future__ import annotations

import numpy as np
import pytest

from api.services import inference_service as svc
from api.services.model_catalog import ModelNotAvailableError

pytestmark = pytest.mark.unit

IMAGE = np.zeros((16, 16, 3), dtype=np.uint8)


def test_the_default_backend_is_onnx_for_both_models():
    service = svc.build_inference_service(env={})

    assert service.backend == "onnx"
    assert service.backend_for("surface") == "onnx"
    assert service.backend_for("weld") == "onnx"


def test_the_global_env_var_moves_every_model_onto_pt():
    service = svc.build_inference_service(env={"INFERENCE_BACKEND": "pt"})

    assert service.backend == "pt"
    assert service.backend_for("weld") == "pt"


def test_a_per_model_flag_overrides_the_global_default():
    service = svc.build_inference_service(env={"INFERENCE_BACKEND_SURFACE": "pt"})

    assert service.backend_for("surface") == "pt"
    assert service.backend_for("weld") == "onnx"
    # No single engine produced everything, so the envelope must not claim one.
    assert service.backend == "mixed"


@pytest.mark.parametrize("value", ["torch", "PT", " pt "])
def test_pt_spellings_are_accepted(value):
    assert svc.build_inference_service(env={"INFERENCE_BACKEND": value}).backend == "pt"


def test_an_unrecognised_backend_name_is_rejected_loudly():
    with pytest.raises(ValueError, match="INFERENCE_BACKEND"):
        svc.build_inference_service(env={"INFERENCE_BACKEND": "tensorrt"})


def test_an_unknown_model_still_404s():
    service = svc.build_inference_service(env={})

    with pytest.raises(svc.UnknownModelError):
        service.predict("nope", IMAGE)


def test_a_missing_onnx_export_raises_instead_of_falling_back_to_pt(monkeypatch):
    """The negative case: no automatic, silent backend swap. Ever."""
    calls = []

    def explode(model):
        calls.append(model)
        raise ModelNotAvailableError("no ONNX export")

    monkeypatch.setattr("api.services.onnx_service.load_model", explode)
    service = svc.build_inference_service(env={})

    with pytest.raises(ModelNotAvailableError):
        service.predict("weld", IMAGE)
    assert calls == ["weld"]


def test_resolve_backend_falls_back_to_the_plain_attribute_for_simple_services():
    """Slice 3a's placeholder has only `backend`; the router must still work."""

    class Simple:
        backend = "placeholder"

    assert svc.resolve_backend(Simple(), "surface") == "placeholder"
