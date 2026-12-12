"""`GET /acceptance-criteria`: the single source of the limits the UI draws.

The endpoint is built from the module constants, so the UI never duplicates a
threshold and a retuned module is reflected without a client change.
"""

from __future__ import annotations

import pytest

from modules.contaminant import rules as contaminant_rules
from modules.vgroove import rules as vgroove_rules

pytestmark = pytest.mark.integration


def test_the_endpoint_reports_the_vgroove_ranges_from_the_module_constants(client):
    response = client.get("/acceptance-criteria")

    assert response.status_code == 200
    vgroove = response.json()["vgroove"]
    assert vgroove["angle_deg"] == {
        "minimum": vgroove_rules.ANGLE_MIN_DEG,
        "maximum": vgroove_rules.ANGLE_MAX_DEG,
        "unit": "°",
        "upper_inclusive": True,
    }
    assert vgroove["root_gap_mm"]["minimum"] == vgroove_rules.GAP_MIN_MM
    assert vgroove["root_gap_mm"]["maximum"] == vgroove_rules.GAP_MAX_MM
    assert vgroove["root_gap_mm"]["unit"] == "mm"


def test_the_contaminant_limits_are_exclusive_upper_bounds(client):
    """`evaluate` fires at ``>= threshold``, so the threshold itself is a reject."""
    contaminant = client.get("/acceptance-criteria").json()["contaminant"]

    assert contaminant["global_area_pct"] == {
        "minimum": None,
        "maximum": contaminant_rules.GLOBAL_AREA_THRESHOLD_PCT,
        "unit": "%",
        "upper_inclusive": False,
    }
    assert contaminant["critical_area_pct"]["maximum"] == (
        contaminant_rules.CRITICAL_AREA_THRESHOLD_PCT
    )
    assert contaminant["critical_area_pct"]["upper_inclusive"] is False


def test_the_standard_is_named(client):
    assert client.get("/acceptance-criteria").json()["standard"] == "AWS D1.1"
