"""The recorded model hash is the one of the weights in memory, not on disk."""

from __future__ import annotations

import hashlib
import shutil

import numpy as np
import pytest

from api.services import model_catalog, onnx_service, provenance, torch_service
from api.services.inference_service import RoutingInferenceService

pytestmark = pytest.mark.unit


@pytest.fixture
def weights(tmp_path, monkeypatch):
    source = model_catalog.onnx_path("weld")
    if not source.exists():
        pytest.skip("no ONNX export in this checkout")
    path = tmp_path / "welding_model.onnx"
    shutil.copy(source, path)
    monkeypatch.setattr(onnx_service, "onnx_path", lambda model: path)
    monkeypatch.setattr(provenance, "onnx_path", lambda model: path)
    onnx_service.reset_sessions()
    provenance.reset_caches()
    yield path
    onnx_service.reset_sessions()
    provenance.reset_caches()


def test_replacing_the_file_does_not_change_the_hash_of_the_loaded_model(weights):
    service = RoutingInferenceService({"weld": "onnx", "surface": "onnx"})
    expected = hashlib.sha256(weights.read_bytes()).hexdigest()
    service.predict("weld", np.zeros((64, 64, 3), dtype=np.uint8))

    weights.write_bytes(b"retrained weights, not loaded yet")

    record = provenance.build(service, "weld", "onnx", b"image")
    assert record.model_sha256 == expected


def test_the_torch_fallback_also_remembers_the_hash_it_loaded(tmp_path, monkeypatch):
    import sys
    import types

    path = tmp_path / "weld.pt"
    path.write_bytes(b"old")
    monkeypatch.setattr(torch_service, "torch_path", lambda model: path)
    monkeypatch.setitem(
        sys.modules, "ultralytics", types.SimpleNamespace(YOLO=lambda p: object())
    )
    torch_service.reset_models()
    try:
        torch_service.load_model("weld")
        path.write_bytes(b"new weights")

        digest = torch_service.TorchInferenceService().model_sha256("weld")
        assert digest == hashlib.sha256(b"old").hexdigest()
    finally:
        torch_service.reset_models()
