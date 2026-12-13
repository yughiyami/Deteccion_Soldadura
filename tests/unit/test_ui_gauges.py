"""Gauge geometry and markup: pure functions, no Streamlit."""

from __future__ import annotations

import math

import pytest

from ui import gauges
from ui.gauges import Limit

pytestmark = pytest.mark.unit

ANGLE = Limit(minimum=55.0, maximum=65.0, unit="°")
GAP = Limit(minimum=2.0, maximum=3.0, unit="mm")
AREA = Limit(minimum=None, maximum=2.0, unit="%", upper_inclusive=False)


# --- limits from the API payload -----------------------------------------------


def test_limit_parses_the_api_payload():
    payload = {"minimum": 55.0, "maximum": 65.0, "unit": "°", "upper_inclusive": True}

    assert Limit.from_payload(payload) == ANGLE


def test_limit_from_a_missing_or_malformed_payload_is_none():
    assert Limit.from_payload(None) is None
    assert Limit.from_payload({}) is None
    assert Limit.from_payload({"unit": "mm"}) is None  # no bound at all
    assert Limit.from_payload("nope") is None


# --- state ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,limit,key",
    [
        (60.0, ANGLE, "ok"),
        (55.0, ANGLE, "ok"),  # inclusive on both ends
        (65.0, ANGLE, "ok"),
        (54.9, ANGLE, "below"),
        (65.1, ANGLE, "above"),
        (1.99, AREA, "ok"),
        (2.0, AREA, "above"),  # the threshold itself fires the rule
        (0.0, AREA, "ok"),
        (None, ANGLE, "no_value"),
        (float("nan"), ANGLE, "no_value"),
        (float("inf"), ANGLE, "no_value"),
        (60.0, None, "no_limits"),
    ],
)
def test_state_of_a_reading(value, limit, key):
    assert gauges.evaluate(value, limit).key == key


def test_every_state_has_a_text_label():
    for key in ("ok", "below", "above", "no_value", "no_limits"):
        assert gauges.STATE_TEXT[key]


# --- scale ----------------------------------------------------------------------


def test_scale_is_derived_from_the_acceptance_band_and_never_negative():
    low, high = gauges.auto_scale(ANGLE)
    assert (low, high) == (35.0, 85.0)

    low, high = gauges.auto_scale(GAP)
    assert low == 0.0 and high == 5.0

    low, high = gauges.auto_scale(AREA)
    assert low == 0.0 and high == 6.0


@pytest.mark.parametrize(
    "value,expected",
    [(0, 0.0), (5, 0.5), (10, 1.0), (-3, 0.0), (99, 1.0)],
)
def test_position_clamps_to_the_scale(value, expected):
    assert gauges.position(value, (0.0, 10.0)) == expected


# --- markup ---------------------------------------------------------------------


def _all(html):
    return html.lower()


def test_angular_gauge_is_accessible_and_states_value_unit_limits_and_state():
    html = gauges.angular_gauge(label="Ángulo incluido", value=60.0, limit=ANGLE)

    assert 'role="img"' in html
    aria = html.split('aria-label="', 1)[1].split('"', 1)[0]
    assert "Ángulo incluido" in aria
    assert "60.0" in aria and "55" in aria and "65" in aria
    assert "Dentro de tolerancia" in aria
    assert "Dentro de tolerancia" in html  # visible text, not only the aria label


def test_state_is_never_communicated_by_colour_alone():
    html = gauges.linear_gauge(label="Separación de raíz", value=4.0, limit=GAP)

    assert "Sobre el límite superior" in html
    assert "<svg" in html and "ndt-state-icon" in html  # an icon next to the text


def test_out_of_scale_value_clamps_the_marker_but_shows_the_real_number():
    html = gauges.angular_gauge(label="Ángulo", value=250.0, limit=ANGLE)

    assert "250.0" in html
    assert "fuera de escala" in html.lower()
    assert 'data-position="1.000"' in html


def test_below_scale_value_is_clamped_to_the_start():
    html = gauges.linear_gauge(label="Área", value=-4.0, limit=AREA)

    assert 'data-position="0.000"' in html
    assert "-4.0" in html


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf")])
def test_missing_or_non_finite_values_render_without_a_marker(bad):
    for render in (gauges.angular_gauge, gauges.linear_gauge):
        html = render(label="Valor", value=bad, limit=ANGLE)

        assert "Sin valor" in html
        assert "data-position" not in html
        assert "nan" not in html.lower().replace("ndt", "")
        assert "inf" not in html.lower().replace("ndt", "").replace("info", "")


def test_unavailable_limits_render_the_value_without_bands_and_say_so():
    html = gauges.linear_gauge(
        label="Separación de raíz", value=2.5, limit=None, scale=(0.0, 10.0), unit="mm"
    )

    assert "2.5" in html
    assert "ndt-band" not in html
    assert "Límites no disponibles" in html


def test_limits_line_uses_the_right_operator_for_each_kind():
    assert "55 – 65°" in gauges.limits_text(ANGLE)
    assert "2 – 3 mm" in gauges.limits_text(GAP)
    assert "< 2 %" in gauges.limits_text(AREA)
    inclusive = Limit(minimum=None, maximum=2.0, unit="%", upper_inclusive=True)
    assert "≤ 2 %" in gauges.limits_text(inclusive)


def test_dynamic_text_is_html_escaped_everywhere():
    hostile = '<script>alert("x")</script>'

    for render in (gauges.angular_gauge, gauges.linear_gauge):
        html = render(label=hostile, value=60.0, limit=ANGLE, unit=hostile)

        assert "<script>" not in html
        assert "&lt;script&gt;" in html
        assert 'alert("x")' not in html  # quotes are escaped inside attributes too


def test_acceptance_band_is_drawn_when_limits_exist():
    assert "ndt-band" in gauges.angular_gauge(label="a", value=60.0, limit=ANGLE)
    assert "ndt-band" in gauges.linear_gauge(label="a", value=1.0, limit=AREA)


def test_marker_position_matches_the_value_on_the_derived_scale():
    html = gauges.angular_gauge(label="a", value=60.0, limit=ANGLE)

    assert 'data-position="0.500"' in html  # 60 is the middle of 35..85
    assert not math.isnan(gauges.position(60.0, (35.0, 85.0)))
