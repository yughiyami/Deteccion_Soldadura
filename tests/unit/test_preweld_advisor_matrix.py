"""Pre-weld advisor: structural invariants over the full input matrix.

Every material x load x thickness band must produce a valid recommendation in
which every number is traceable (confidence + source) and every null explains
itself. This is the safety net behind the hand-written golden tests.
"""

from __future__ import annotations

import dataclasses
import math

import pytest

from modules.preweld_advisor import (
    SOURCES,
    Confidence,
    Load,
    MaterialId,
    Measure,
    Recommendation,
    recommend,
)
from tests.unit.preweld_helpers import (
    iter_measures,
    iter_source_ids,
    options,
)

pytestmark = pytest.mark.unit

MATERIALS = list(MaterialId)
LOADS = list(Load)
THICKNESSES = [0.5, 2.0, 3.0, 3.2, 6.0, 6.4, 10.0, 19.0, 25.0, 38.0, 50.0, 63.5, 80.0, 300.0]


def test_the_catalogue_has_the_twelve_requested_materials_and_three_loads():
    assert {m.value for m in MaterialId} == {
        "astm_a36",
        "astm_a572_50",
        "astm_a53_b",
        "astm_a106_b",
        "astm_a514",
        "aisi_1045",
        "aisi_4140",
        "ss_304l",
        "ss_316l",
        "al_6061_t6",
        "al_5083",
        "fundicion_gris",
    }
    assert {load.value for load in Load} == {"estatica", "dinamica", "estructural"}


@pytest.mark.parametrize("material", MATERIALS)
@pytest.mark.parametrize("load", LOADS)
@pytest.mark.parametrize("thickness", THICKNESSES)
def test_every_combination_returns_a_traceable_recommendation(material, load, thickness):
    rec = recommend(material, load, thickness)

    assert isinstance(rec, Recommendation)
    assert rec.primary.designation
    assert rec.primary.process in {"SMAW", "GMAW"}
    assert rec.disclaimer
    assert rec.material_label
    assert rec.thickness_mm == thickness

    measures = list(iter_measures(rec))
    assert measures, "a recommendation without numbers is suspicious"
    for measure in measures:
        has_value = measure.minimum is not None or measure.maximum is not None
        if has_value:
            assert isinstance(measure.confidence, Confidence)
            assert measure.source_ids, measure
            for number in (measure.minimum, measure.maximum):
                assert number is None or math.isfinite(number)
        else:
            assert measure.reason and measure.reason.strip(), measure

    # Every option carries its own provenance.
    for opt in options(rec):
        assert isinstance(opt.confidence, Confidence)
        assert opt.source_ids
        assert opt.rationale

    # Advice items are structured.
    for item in (*rec.warnings, *rec.process_advice):
        assert item.severity in {"info", "precaucion", "critico"}
        assert item.text and item.code
        assert isinstance(item.confidence, Confidence)
        assert item.source_ids

    # `sources` is exactly the set of sources actually cited.
    cited = set(iter_source_ids(rec))
    assert {s.id for s in rec.sources} == cited
    assert all(s.id in SOURCES for s in rec.sources)
    assert len({s.id for s in rec.sources}) == len(rec.sources)


@pytest.mark.parametrize("material", MATERIALS)
def test_requires_qualified_wps_flags(material):
    always = {
        MaterialId.ASTM_A514,
        MaterialId.AISI_1045,
        MaterialId.AISI_4140,
    }
    rec = recommend(material, Load.ESTATICA, 10.0)
    assert rec.requires_qualified_wps is (MaterialId(material) in always)


def test_recommendations_are_frozen():
    rec = recommend("astm_a36", "estatica", 10)
    with pytest.raises(dataclasses.FrozenInstanceError):
        rec.requires_qualified_wps = True  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        rec.primary.designation = "X"  # type: ignore[misc]


def test_recommendation_is_json_serialisable():
    import json

    for material in MATERIALS:
        payload = recommend(material, "dinamica", 12.5).to_dict()
        json.dumps(payload, allow_nan=False)


def test_strings_and_enums_are_accepted_interchangeably():
    assert recommend("astm_a36", "estatica", 10) == recommend(
        MaterialId.ASTM_A36, Load.ESTATICA, 10.0
    )


def test_measure_rejects_inconsistent_construction():
    with pytest.raises(ValueError):  # null without a reason
        Measure(unit="A")
    with pytest.raises(ValueError):  # value without provenance
        Measure(unit="A", minimum=1.0, maximum=2.0)
    with pytest.raises(ValueError):  # non-finite
        Measure(
            unit="A",
            minimum=float("nan"),
            maximum=2.0,
            confidence=Confidence.VERIFICADO,
            source_ids=("ufc_3_320_01a",),
        )
    with pytest.raises(ValueError):  # inverted range
        Measure(
            unit="A",
            minimum=3.0,
            maximum=2.0,
            confidence=Confidence.VERIFICADO,
            source_ids=("ufc_3_320_01a",),
        )
    with pytest.raises(ValueError):  # typical means a single value
        Measure(
            unit="A",
            minimum=1.0,
            maximum=2.0,
            typical=True,
            confidence=Confidence.VERIFICADO,
            source_ids=("ufc_3_320_01a",),
        )
