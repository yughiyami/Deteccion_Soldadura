"""Pure helpers of the golden-pattern panel (AppTest cannot drive file uploads)."""

from ui.api_client import ApiError
from ui.components.pattern_panel import explain_error, pattern_label


def test_a_422_is_reported_as_a_capture_rejection_with_the_module_detail_and_a_hint():
    message, hint = explain_error(ApiError(422, "no ArUco marker in reference image"))

    assert message == "Captura de patrón RECHAZADA por el módulo: no ArUco marker in reference image"
    assert "El patrón no se guardó" in hint and "ArUco" in hint


def test_any_other_status_is_a_plain_error_without_a_hint():
    message, hint = explain_error(ApiError(500, "boom"))

    assert message == "Error 500: boom"
    assert hint is None


def test_the_pattern_label_trims_the_timestamp_to_the_minute():
    label = pattern_label({
        "id": "6eedd1ec-aaaa", "material": "ASTM A36", "lote": "L-001",
        "capture_date": "2026-12-11T19:14:52.544486+00:00",
    })

    assert label == "ASTM A36 / L-001 — 2026-12-11 19:14 (6eedd1ec)"


def test_the_pattern_label_survives_a_missing_date():
    label = pattern_label({"id": "abcdef012345", "material": "A", "lote": "B", "capture_date": None})

    assert label == "A / B — sin fecha (abcdef01)"
