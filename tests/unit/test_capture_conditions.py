"""ISO 17637 clause 4 viewing conditions: a pure precaution check, never a gate."""

from __future__ import annotations

import math

import pytest

import capture_conditions as cc

pytestmark = pytest.mark.unit


def fields(deviations):
    return [d.field for d in deviations]


def test_nothing_entered_means_nothing_to_warn_about():
    assert cc.evaluate() == []
    assert cc.evaluate(None, None, None) == []


def test_conditions_inside_the_limits_raise_no_deviation():
    assert cc.evaluate(illuminance_lx=500, viewing_distance_mm=450, viewing_angle_deg=45) == []


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({"illuminance_lx": 349.9}, ["illuminance_lx"]),
        ({"viewing_distance_mm": 600.1}, ["viewing_distance_mm"]),
        ({"viewing_angle_deg": 29.9}, ["viewing_angle_deg"]),
        (
            {"illuminance_lx": 100, "viewing_distance_mm": 900, "viewing_angle_deg": 10},
            ["illuminance_lx", "viewing_distance_mm", "viewing_angle_deg"],
        ),
    ],
)
def test_each_quantity_outside_its_limit_is_reported(kwargs, expected):
    assert fields(cc.evaluate(**kwargs)) == expected


@pytest.mark.parametrize(
    "kwargs",
    [{"illuminance_lx": 350}, {"viewing_distance_mm": 600}, {"viewing_angle_deg": 30}],
)
def test_the_limits_themselves_are_compliant(kwargs):
    assert cc.evaluate(**kwargs) == []


def test_only_the_entered_quantities_are_judged():
    assert fields(cc.evaluate(illuminance_lx=200)) == ["illuminance_lx"]


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, "abc", True, [1]])
def test_values_that_are_not_finite_numbers_count_as_not_entered(bad):
    assert cc.evaluate(illuminance_lx=bad, viewing_distance_mm=bad, viewing_angle_deg=bad) == []


def test_numeric_strings_are_not_coerced():
    assert cc.evaluate(illuminance_lx="100") == []


def test_zero_is_a_real_reading_below_the_minimum():
    assert fields(cc.evaluate(illuminance_lx=0)) == ["illuminance_lx"]


def test_each_deviation_states_the_entered_value_and_the_limit_in_spanish():
    [deviation] = cc.evaluate(illuminance_lx=120)

    assert deviation.value == 120
    assert deviation.limit == cc.ILLUMINANCE_MIN_LX == 350
    assert "120" in deviation.message and "350" in deviation.message
    assert "lx" in deviation.message


def test_the_limits_come_from_iso_17637_clause_4():
    assert cc.ILLUMINANCE_MIN_LX == 350
    assert cc.ILLUMINANCE_RECOMMENDED_LX == 500
    assert cc.DISTANCE_MAX_MM == 600
    assert cc.ANGLE_MIN_DEG == 30


def test_the_pdf_statement_is_none_when_compliant_or_empty():
    assert cc.out_of_standard_statement([]) is None
    assert cc.out_of_standard_statement(cc.evaluate(illuminance_lx=500)) is None


def test_the_pdf_statement_names_the_standard_and_every_deviation():
    statement = cc.out_of_standard_statement(
        cc.evaluate(illuminance_lx=100, viewing_angle_deg=10)
    )

    assert statement.startswith("Condiciones de observación fuera de ISO 17637")
    assert "100" in statement and "10" in statement
    assert statement.count(";") == 1  # two deviations, one separator
