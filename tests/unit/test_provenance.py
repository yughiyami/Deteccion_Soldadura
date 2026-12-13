"""Provenance of an inference: model file hash, thresholds, image hash, version."""

from __future__ import annotations

import hashlib
import subprocess

import pytest

from api.services import model_catalog, provenance

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _fresh_caches(monkeypatch):
    provenance.reset_caches()
    monkeypatch.delenv(provenance.GIT_COMMIT_ENV, raising=False)
    yield
    provenance.reset_caches()


def test_sha256_of_bytes_is_the_standard_hex_digest():
    assert provenance.sha256_bytes(b"abc") == hashlib.sha256(b"abc").hexdigest()
    assert len(provenance.sha256_bytes(b"")) == 64


def test_file_sha256_matches_hashlib(tmp_path):
    path = tmp_path / "model.onnx"
    path.write_bytes(b"weights" * 1000)

    assert provenance.file_sha256(path) == hashlib.sha256(b"weights" * 1000).hexdigest()


def test_a_missing_file_has_no_hash(tmp_path):
    assert provenance.file_sha256(tmp_path / "absent.onnx") is None


def test_the_model_file_is_hashed_once_and_not_per_request(tmp_path, monkeypatch):
    path = tmp_path / "model.onnx"
    path.write_bytes(b"x" * 100)
    calls = []
    real = provenance._digest_file

    def counting(target):
        calls.append(target)
        return real(target)

    monkeypatch.setattr(provenance, "_digest_file", counting)

    first = provenance.file_sha256(path)
    second = provenance.file_sha256(path)

    assert first == second
    assert len(calls) == 1


def test_a_replaced_model_file_is_hashed_again(tmp_path):
    path = tmp_path / "model.onnx"
    path.write_bytes(b"old weights")
    old = provenance.file_sha256(path)

    path.write_bytes(b"new weights, different size")

    assert provenance.file_sha256(path) != old


# --- which file answers for a model ----------------------------------------------


def test_the_model_file_follows_the_backend():
    assert provenance.model_file("weld", "onnx") == model_catalog.onnx_path("weld")
    assert provenance.model_file("surface", "pt") == model_catalog.torch_path("surface")


@pytest.mark.parametrize("backend", ["placeholder", "mixed", "other"])
def test_a_backend_without_weights_has_no_model_file(backend):
    assert provenance.model_file("weld", backend) is None


# --- commit ----------------------------------------------------------------------


def test_the_commit_can_be_injected_by_the_environment(monkeypatch):
    monkeypatch.setenv(provenance.GIT_COMMIT_ENV, "abc1234")
    provenance.reset_caches()

    assert provenance.git_commit() == "abc1234"


def test_the_commit_is_omitted_when_git_is_unavailable(monkeypatch):
    def boom(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", boom)
    provenance.reset_caches()

    assert provenance.git_commit() is None


def test_the_commit_is_omitted_when_git_fails(monkeypatch):
    class Done:
        returncode = 128
        stdout = ""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Done())
    provenance.reset_caches()

    assert provenance.git_commit() is None


def test_a_commit_with_unexpected_characters_is_rejected(monkeypatch):
    monkeypatch.setenv(provenance.GIT_COMMIT_ENV, "abc; rm -rf /")
    provenance.reset_caches()

    assert provenance.git_commit() is None


# --- the record ---------------------------------------------------------------------


class _Service:
    backend = "onnx"
    conf_threshold = 0.25
    iou_threshold = 0.7

    def predict(self, model, image):  # pragma: no cover - not called
        return []


def test_build_collects_the_model_threshold_and_image_evidence():
    record = provenance.build(_Service(), "weld", "onnx", b"image-bytes")

    assert record.model_name == model_catalog.onnx_path("weld").name
    assert record.backend == "onnx"
    assert record.model_sha256 == provenance.file_sha256(model_catalog.onnx_path("weld"))
    assert record.confidence_threshold == 0.25
    assert record.iou_threshold == 0.7
    assert record.image_sha256 == hashlib.sha256(b"image-bytes").hexdigest()
    assert record.app_version == provenance.APP_VERSION


def test_a_service_that_does_not_expose_thresholds_reports_them_as_unknown():
    class Bare:
        backend = "placeholder"

        def predict(self, model, image):  # pragma: no cover
            return []

    record = provenance.build(Bare(), "weld", "placeholder", b"x")

    assert record.model_name is None and record.model_sha256 is None
    assert record.confidence_threshold is None and record.iou_threshold is None


def test_the_colour_filter_status_is_only_reported_when_asked_for():
    plain = provenance.build(_Service(), "weld", "onnx", b"x")
    stained = provenance.build(_Service(), "surface", "onnx", b"x", colour_filter=True)

    assert plain.colour_filter_status is None
    assert stained.colour_filter_status == "sin calibrar con fotos reales"
