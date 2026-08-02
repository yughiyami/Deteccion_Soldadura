"""Module A pipeline unit tests.

Spec: openspec/changes/pre-weld-modules/specs/contaminant-detection/spec.md
Design: openspec/changes/pre-weld-modules/design.md (Module A Pipeline)
"""

from __future__ import annotations

import numpy as np
import pytest

import modules.contaminant as contaminant
from modules.contaminant import color
from tests.unit.fixtures import contaminant as fx

pytestmark = pytest.mark.unit

GLOBAL_RULE = "global area rule (AWS D1.1, threshold=2.0%)"
CRITICAL_RULE = "critical sub-zone rule (threshold=0.5%)"


# --- Requirement: Illumination Normalization and Specular Handling ---------


def test_to_lab_returns_cie_scaled_lab():
    """BGR -> CIELAB conversion must yield true CIE units (L in [0,100])."""
    bgr = np.zeros((2, 2, 3), dtype=np.uint8)
    bgr[:] = (255, 255, 255)

    lab = color.to_lab(bgr)

    assert lab.dtype == np.float32
    assert lab.shape == (2, 2, 3)
    assert lab[..., 0] == pytest.approx(100.0, abs=0.5)
    assert lab[..., 1] == pytest.approx(0.0, abs=0.5)
    assert lab[..., 2] == pytest.approx(0.0, abs=0.5)


def test_to_lab_neutral_gray_has_near_zero_chroma():
    bgr = np.full((4, 4, 3), 128, dtype=np.uint8)

    lab = color.to_lab(bgr)

    assert np.all(np.abs(lab[..., 1]) < 1.0)
    assert np.all(np.abs(lab[..., 2]) < 1.0)
    assert 40.0 < float(lab[..., 0].mean()) < 70.0


def test_specular_mask_flags_saturated_low_chroma_pixels():
    """Scenario: Capture contains specular highlights.

    Specular pixels are L-saturated (>= 245 on the 8-bit scale, i.e. >= 96.08
    in CIE units) AND low chroma.
    """
    bgr = np.full((4, 4, 3), 128, dtype=np.uint8)
    bgr[0, 0] = (252, 252, 252)  # blown-out neutral highlight
    lab = color.to_lab(bgr)

    mask = color.specular_mask(lab)

    assert mask.shape == (4, 4)
    assert mask.dtype == bool
    assert bool(mask[0, 0]) is True
    assert mask.sum() == 1


def test_specular_mask_does_not_flag_bright_saturated_colour():
    """A bright but strongly chromatic pixel is NOT a specular highlight."""
    bgr = np.full((3, 3, 3), 128, dtype=np.uint8)
    bgr[1, 1] = (0, 255, 255)  # vivid yellow: high L, high chroma
    lab = color.to_lab(bgr)

    mask = color.specular_mask(lab)

    assert bool(mask[1, 1]) is False


def test_specular_pixels_excluded_from_valid_area():
    """Excluded highlight pixels must not count toward the ROI valid area."""
    capture = fx.specular_capture(coverage=0.25)
    x, y, w, h = fx.ROI
    lab = color.to_lab(capture[y : y + h, x : x + w])

    mask = color.specular_mask(lab)
    valid = ~mask

    assert mask.sum() == pytest.approx(0.25 * fx.ROI_AREA, rel=0.02)
    assert valid.sum() == pytest.approx(0.75 * fx.ROI_AREA, rel=0.02)


def test_illumination_normalize_shifts_only_l_channel():
    """ADR: L-channel mean matching only; a/b are left untouched (no CLAHE)."""
    lab = np.zeros((4, 4, 3), dtype=np.float32)
    lab[..., 0] = 40.0
    lab[..., 1] = 5.0
    lab[..., 2] = -3.0
    valid = np.ones((4, 4), dtype=bool)

    out = color.illumination_normalize(lab, pattern_mean_l=50.0, valid_mask=valid)

    assert float(out[..., 0].mean()) == pytest.approx(50.0, abs=1e-4)
    assert np.allclose(out[..., 1], lab[..., 1])
    assert np.allclose(out[..., 2], lab[..., 2])


def test_illumination_normalize_uses_non_specular_pixels_only():
    lab = np.zeros((2, 4, 3), dtype=np.float32)
    lab[..., 0] = 40.0
    lab[0, 0, 0] = 100.0  # specular outlier that must not bias the shift
    valid = np.ones((2, 4), dtype=bool)
    valid[0, 0] = False

    out = color.illumination_normalize(lab, pattern_mean_l=45.0, valid_mask=valid)

    assert float(out[valid][:, 0].mean()) == pytest.approx(45.0, abs=1e-4)


def test_illumination_normalize_is_a_noop_without_valid_pixels():
    lab = np.full((2, 2, 3), 10.0, dtype=np.float32)
    valid = np.zeros((2, 2), dtype=bool)

    out = color.illumination_normalize(lab, pattern_mean_l=50.0, valid_mask=valid)

    assert np.allclose(out, lab)


# --- Public API shape -----------------------------------------------------


def test_public_api_exposes_inspect_and_result():
    assert callable(contaminant.inspect)
    assert hasattr(contaminant, "ContaminantResult")


def test_result_field_set_is_exactly_the_contracted_one():
    """Load-bearing for Slice 2's SQLite schema and Slice 3a's API contract."""
    import dataclasses

    fields = [f.name for f in dataclasses.fields(contaminant.ContaminantResult)]

    assert fields == [
        "verdict",
        "cause",
        "fired_rules",
        "global_area_pct",
        "critical_area_pct",
    ]


# --- Requirement: Global Contaminated-Area Rule (AWS D1.1) ----------------


def test_clean_capture_is_aprobado():
    """Scenario: Global contamination below threshold."""
    result = contaminant.inspect(fx.clean_capture(), fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.APROBADO
    assert result.cause is None
    assert result.fired_rules == []
    assert result.global_area_pct < 2.0


def test_global_contamination_above_threshold_is_rechazado():
    """Scenario: Global contamination exceeds threshold."""
    capture = fx.contaminated_capture(global_pct=3.0)

    result = contaminant.inspect(capture, fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.RECHAZADO
    assert result.cause is None
    assert GLOBAL_RULE in result.fired_rules
    assert result.global_area_pct >= 2.0


def test_global_contamination_below_threshold_is_aprobado():
    capture = fx.contaminated_capture(global_pct=1.0)

    result = contaminant.inspect(capture, fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.APROBADO
    assert result.fired_rules == []
    assert 0.5 < result.global_area_pct < 2.0


# --- Requirement: Critical Sub-Zone Rule Near Bevel -----------------------


def test_critical_sub_zone_fires_alone():
    """Scenario: Critical sub-zone exceeds threshold (global rule silent)."""
    capture = fx.contaminated_capture(critical_pct=2.0)

    result = contaminant.inspect(capture, fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.RECHAZADO
    assert result.fired_rules == [CRITICAL_RULE]
    assert result.global_area_pct < 2.0
    assert result.critical_area_pct >= 0.5


def test_critical_sub_zone_below_threshold_is_aprobado():
    capture = fx.contaminated_capture(critical_pct=0.2)

    result = contaminant.inspect(capture, fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.APROBADO
    assert result.fired_rules == []
    assert result.critical_area_pct < 0.5


def test_both_rules_fire_and_both_are_reported():
    """Scenario: Both rules fire."""
    capture = fx.contaminated_capture(global_pct=3.0, critical_pct=2.0)

    result = contaminant.inspect(capture, fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.RECHAZADO
    assert result.fired_rules == [GLOBAL_RULE, CRITICAL_RULE]


# --- NO MEDIBLE decision tree (4 branches) --------------------------------


def test_no_medible_pattern_not_selected():
    """Scenario: No pattern selected."""
    result = contaminant.inspect(fx.clean_capture(), None)

    assert result.verdict == contaminant.Verdict.NO_MEDIBLE
    assert result.cause == "pattern not selected"
    assert result.fired_rules == []
    assert result.global_area_pct is None
    assert result.critical_area_pct is None


def test_no_medible_reference_marker_not_found_in_capture():
    """Scenario: Reference marker not found in capture."""
    result = contaminant.inspect(fx.capture_without_marker(), fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.NO_MEDIBLE
    assert result.cause == "reference marker not found in capture"
    assert result.fired_rules == []
    assert result.global_area_pct is None


def test_no_medible_alignment_error_exceeds_tolerance():
    """Scenario: Alignment error exceeds tolerance."""
    result = contaminant.inspect(
        fx.misaligned_capture(shift_px=14), fx.golden_pattern()
    )

    assert result.verdict == contaminant.Verdict.NO_MEDIBLE
    assert result.cause == "alignment error exceeds tolerance"
    assert result.fired_rules == []


def test_no_medible_insufficient_valid_area():
    """Scenario: Insufficient valid area after specular exclusion."""
    result = contaminant.inspect(fx.specular_capture(coverage=0.60), fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.NO_MEDIBLE
    assert result.cause == "specular area exceeds threshold (insufficient valid area)"
    assert result.global_area_pct is None
    assert result.critical_area_pct is None


def test_no_medible_is_never_conflated_with_rechazado():
    no_medible = [
        contaminant.inspect(fx.clean_capture(), None),
        contaminant.inspect(fx.capture_without_marker(), fx.golden_pattern()),
        contaminant.inspect(fx.misaligned_capture(shift_px=14), fx.golden_pattern()),
        contaminant.inspect(fx.specular_capture(coverage=0.60), fx.golden_pattern()),
    ]

    causes = {r.cause for r in no_medible}
    assert len(causes) == 4
    for result in no_medible:
        assert result.verdict == contaminant.Verdict.NO_MEDIBLE
        assert result.verdict != contaminant.Verdict.RECHAZADO
        assert result.fired_rules == []


def test_specular_highlights_do_not_count_as_contamination():
    """Scenario: Capture contains specular highlights (below the 50% gate)."""
    result = contaminant.inspect(fx.specular_capture(coverage=0.25), fx.golden_pattern())

    assert result.verdict == contaminant.Verdict.APROBADO
    assert result.global_area_pct < 2.0


def test_sigma_delta_e_is_read_from_the_pattern_and_never_recomputed(monkeypatch):
    """The live pipeline must not call compute_signature on a production frame."""
    from modules.contaminant import signature as signature_module

    def explode(*_args, **_kwargs):  # pragma: no cover - must never run
        raise AssertionError("sigma_delta_e was recomputed from a production capture")

    pattern = fx.golden_pattern()  # signature computed ONCE, at capture time
    monkeypatch.setattr(signature_module, "compute_signature", explode)

    result = contaminant.inspect(fx.clean_capture(), pattern)

    assert result.verdict == contaminant.Verdict.APROBADO


def test_k_is_configurable_through_the_inspection_config():
    pattern = fx.golden_pattern()
    capture = fx.clean_capture()

    strict = contaminant.inspect(
        capture, pattern, config=contaminant.InspectionConfig(k=0.05)
    )
    default = contaminant.inspect(capture, pattern)

    assert strict.global_area_pct > default.global_area_pct
