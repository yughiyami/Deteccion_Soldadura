"""Recorded welding current/voltage versus the advisor's recommended range."""

from __future__ import annotations

import pytest

from ui import precaution

pytestmark = pytest.mark.unit


def measure(minimum, maximum, unit, typical=False):
    return {"unit": unit, "minimum": minimum, "maximum": maximum, "typical": typical,
            "reason": None if minimum is not None or maximum is not None else "sin dato"}


def recommendation(amperage=(140.0, 200.0), voltage=(23.2, 28.0), typical=False):
    return {
        "primary": {
            "designation": "E7018",
            "parameters": {
                "amperage_a": measure(*amperage, "A", typical),
                "voltage_v": measure(*voltage, "V", typical),
            },
        },
        "material_label": "ASTM A36",
        "thickness_mm": 10.0,
    }


def test_values_inside_the_range_raise_no_notice():
    assert precaution.electrical_notices(recommendation(), 160.0, 25.0) == []


def test_range_edges_are_inside():
    assert precaution.electrical_notices(recommendation(), 140.0, 28.0) == []


def test_current_above_the_range_raises_a_notice_naming_value_and_range():
    notices = precaution.electrical_notices(recommendation(), 230.0, 25.0)

    assert len(notices) == 1
    notice = notices[0]
    assert notice.quantity == "amperaje" and notice.direction == "above"
    assert "230" in notice.text and "140" in notice.text and "200" in notice.text
    assert "A" in notice.text and "E7018" in notice.text


def test_voltage_below_the_range_raises_a_notice():
    notices = precaution.electrical_notices(recommendation(), 160.0, 20.0)

    assert [n.quantity for n in notices] == ["voltaje"]
    assert notices[0].direction == "below"


def test_both_out_of_range_raise_two_notices():
    assert len(precaution.electrical_notices(recommendation(), 10.0, 90.0)) == 2


@pytest.mark.parametrize("unrecorded", [0, 0.0, None, float("nan"), "", -1.0])
def test_unrecorded_values_never_raise_a_notice(unrecorded):
    assert precaution.electrical_notices(recommendation(), unrecorded, unrecorded) == []


def test_a_null_range_never_raises_a_notice():
    rec = recommendation(amperage=(None, None), voltage=(None, None))

    assert precaution.electrical_notices(rec, 999.0, 999.0) == []


def test_a_one_sided_range_checks_only_the_known_bound():
    rec = recommendation(amperage=(None, 200.0), voltage=(23.0, None))

    assert [n.quantity for n in precaution.electrical_notices(rec, 250.0, 10.0)] == [
        "amperaje", "voltaje",
    ]
    assert precaution.electrical_notices(rec, 5.0, 99.0) == []


def test_typical_single_values_are_not_treated_as_a_range():
    rec = recommendation(amperage=(150.0, 150.0), voltage=(24.0, 24.0), typical=True)

    assert precaution.electrical_notices(rec, 190.0, 30.0) == []


@pytest.mark.parametrize("missing", [None, {}, {"primary": None}, {"primary": {}}])
def test_no_recommendation_means_no_notice(missing):
    assert precaution.electrical_notices(missing, 500.0, 500.0) == []


def test_a_notice_is_a_precaution_not_a_rejection():
    notices = precaution.electrical_notices(recommendation(), 230.0, 25.0)

    assert "precaución" in notices[0].text.lower()
    assert "rechaz" not in notices[0].text.lower()


# --- ISO 17637 viewing conditions (clause 4) ------------------------------------------


def test_no_capture_notice_when_nothing_was_entered_or_all_is_compliant():
    assert precaution.capture_notices({}) == []
    assert precaution.capture_notices(
        {"iluminancia_lx": 500.0, "distancia_observacion_mm": 400.0, "angulo_observacion_deg": 45.0}
    ) == []


def test_each_out_of_standard_quantity_raises_one_notice_that_never_blocks():
    notices = precaution.capture_notices(
        {"iluminancia_lx": 120.0, "distancia_observacion_mm": 900.0, "angulo_observacion_deg": 10.0}
    )

    assert len(notices) == 3
    text = " ".join(notices)
    assert "120" in text and "900" in text and "10" in text
    assert all("ISO 17637" not in n or "precaución" in n.lower() for n in notices)


def test_unset_quantities_are_not_judged():
    assert precaution.capture_notices({"iluminancia_lx": None, "distancia_observacion_mm": None}) == []
