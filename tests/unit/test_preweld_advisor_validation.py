"""Pre-weld advisor: input validation and parity with the research document."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from modules.preweld_advisor import MAX_THICKNESS_MM, recommend
from modules.preweld_advisor import catalog, electrical

pytestmark = pytest.mark.unit

DOC = Path(__file__).resolve().parents[2] / "docs" / "investigacion_fase2.md"


@pytest.mark.parametrize(
    "thickness",
    [0, 0.0, -1, -0.001, float("nan"), float("inf"), float("-inf"), True, False, "10", None, [10], 300.01, 1e9],
)
def test_invalid_thickness_raises_value_error(thickness):
    with pytest.raises(ValueError):
        recommend("astm_a36", "estatica", thickness)


def test_thickness_bounds_are_inclusive_at_the_top_and_exclusive_at_zero():
    assert recommend("astm_a36", "estatica", MAX_THICKNESS_MM).thickness_mm == MAX_THICKNESS_MM
    assert recommend("astm_a36", "estatica", 0.01).thickness_mm == 0.01
    assert MAX_THICKNESS_MM == 300.0


def test_the_error_message_never_echoes_untrusted_input():
    with pytest.raises(ValueError) as excinfo:
        recommend("astm_a36", "estatica", "<script>alert(1)</script>")
    assert "script" not in str(excinfo.value)


@pytest.mark.parametrize("material", ["acero", "", None, 5, "ASTM_A36 "])
def test_unknown_material_raises_value_error(material):
    with pytest.raises(ValueError):
        recommend(material, "estatica", 10)


@pytest.mark.parametrize("load", ["static", "", None, 1])
def test_unknown_load_raises_value_error(load):
    with pytest.raises(ValueError):
        recommend("astm_a36", load, 10)


@pytest.mark.parametrize("contaminant", ["oxido", "AGUA", "", 3])
def test_unknown_contaminant_raises_value_error(contaminant):
    with pytest.raises(ValueError):
        recommend("astm_a36", "estatica", 10, contaminant=contaminant)


@pytest.mark.parametrize(
    "temperature", [float("nan"), float("inf"), True, "5", -200.0, 500.0]
)
def test_invalid_base_metal_temperature_raises_value_error(temperature):
    with pytest.raises(ValueError):
        recommend("astm_a36", "estatica", 10, base_metal_temp_c=temperature)


@pytest.mark.parametrize("flag", ["low_temperature_service", "galvanized"])
@pytest.mark.parametrize("value", [1, "yes", None])
def test_boolean_flags_must_be_booleans(flag, value):
    with pytest.raises(ValueError):
        recommend("astm_a36", "estatica", 10, **{flag: value})


# --- Parity: the code must not drift from the research document ---------------------


def _doc_text() -> str:
    return DOC.read_text(encoding="utf-8")


def _numbers(cell: str):
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", cell)]


def test_d1_1_table_matches_the_document():
    rows = []
    for line in _doc_text().splitlines():
        if re.match(r"\|\s*(3 a 19|> 19 a 38|> 38 a 63\.5|> 63\.5) mm", line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows.append((_numbers(cells[1])[-1], _numbers(cells[2])[-1]))
    assert len(rows) == 4
    assert [a for a, _ in rows] == [row.cat_a_c for row in catalog.D1_1_TABLE]
    assert [b for _, b in rows] == [row.cat_b_c for row in catalog.D1_1_TABLE]


def test_smaw_amperage_ranges_match_the_document():
    text = _doc_text()
    doc = {}
    for designation in ("E6010", "E6013", "E7018"):
        line = next(l for l in text.splitlines() if l.startswith(f"| {designation} |"))
        cells = [c.strip() for c in line.strip("|").split("|")]
        doc[designation] = [
            tuple(_numbers(c)) if "sin dato" not in c else None for c in cells[1:4]
        ]
    for designation, expected in doc.items():
        data = electrical.SMAW[designation]
        actual = {row.diameter_mm: row.amps for row in data.rows}
        for diameter, doc_range in zip((2.4, 3.2, 4.0), expected):
            if doc_range is None:
                assert diameter not in actual
            else:
                assert actual[diameter] == doc_range


def test_hobart_table_matches_the_document():
    text = _doc_text()
    section = text.split("Aluminio, argón puro")[1].split("**Sin dato verificado:**")[0]
    parsed = {}
    for line in section.splitlines():
        m = re.match(
            r"\|\s*([\d.]+) mm\s*\|\s*([\d.]+) mm\s*\|\s*(\d+) A, (\d+) V\s*\|\s*(\d+) A, (\d+) V\s*\|",
            line,
        )
        if m:
            wire, thick, a4, v4, a5, v5 = (float(g) for g in m.groups())
            parsed[(wire, thick)] = ((a4, v4), (a5, v5))
    assert len(parsed) == 12
    actual = {(r.wire_mm, r.thickness_mm): (r.col_4xxx, r.col_5xxx) for r in electrical.HOBART_ROWS}
    assert actual == parsed


def test_er70s6_table_matches_the_document():
    text = _doc_text()
    section = text.split("ER70S-6, DC+")[1].split("Aluminio, argón puro")[0]
    parsed = []
    for line in section.splitlines():
        m = re.match(
            r"\|\s*([\d.]+) mm(?: \(0\.045\"\))?\s*\|\s*(\w+)\s*\|\s*([^|]+?)\s*\|\s*(\d+)-(\d+) V\s*\|\s*(\d+)-(\d+) A",
            line,
        )
        if m:
            wire, mode, gas, v1, v2, a1, a2 = m.groups()
            parsed.append((float(wire), mode, gas, (float(v1), float(v2)), (float(a1), float(a2))))
    assert len(parsed) == 5
    actual = [(r.wire_mm, r.volts, r.amps) for r in electrical.ER70S6_ROWS]
    assert [(w, v, a) for w, _, _, v, a in parsed] == actual


def test_the_module_is_pure_stdlib():
    """No FastAPI, no OpenCV, no third-party import anywhere in the package."""
    import ast
    import sys

    package = Path(__file__).resolve().parents[2] / "modules" / "preweld_advisor"
    offenders = []
    for path in package.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots = [(node.module or "").split(".")[0]]
            else:
                continue
            offenders += [
                f"{path.name}: {root}" for root in roots if root not in sys.stdlib_module_names
            ]
    assert not offenders, offenders
