"""Catalogue data: materials, loads and preheat tables.

Data only, no rules. Every number below is copied from
``docs/investigacion_fase2.md`` section 2 (the section is cited per constant);
nothing here comes from outside that document. Input sanity bounds at the end
are NOT welding data.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional, Tuple


class MaterialId(str, Enum):
    ASTM_A36 = "astm_a36"
    ASTM_A572_50 = "astm_a572_50"
    ASTM_A53_B = "astm_a53_b"
    ASTM_A106_B = "astm_a106_b"
    ASTM_A514 = "astm_a514"
    AISI_1045 = "aisi_1045"
    AISI_4140 = "aisi_4140"
    SS_304L = "ss_304l"
    SS_316L = "ss_316l"
    AL_6061_T6 = "al_6061_t6"
    AL_5083 = "al_5083"
    FUNDICION_GRIS = "fundicion_gris"


class Load(str, Enum):
    ESTATICA = "estatica"
    DINAMICA = "dinamica"
    ESTRUCTURAL = "estructural"


LOAD_LABELS: Dict[Load, str] = {
    Load.ESTATICA: "Estática",
    Load.DINAMICA: "Dinámica",
    Load.ESTRUCTURAL: "Estructural",
}

#: Contaminant vocabulary = verdicts of ``modules.stain_color`` (OXIDO / ACEITE).
CONTAMINANTS = ("OXIDO", "ACEITE")


class Family(str, Enum):
    CARBON_STEEL = "acero_carbono"  # D1.1 table (A36, A572-50, A53 B, A106 B)
    QUENCHED_TEMPERED = "templado_revenido"  # A514
    MEDIUM_CARBON = "medio_carbono"  # AISI 1045
    LOW_ALLOY = "baja_aleacion"  # AISI 4140
    STAINLESS = "inoxidable"
    ALUMINIUM = "aluminio"
    CAST_IRON = "fundicion"


@dataclass(frozen=True)
class Material:
    id: MaterialId
    label: str
    family: Family
    #: Listed under D1.1 category A (SMAW without low hydrogen): A36, A53 Gr. B.
    d1_1_category_a: bool = False
    #: Row taken by analogy, not listed in the consulted table (A106 Gr. B).
    d1_1_by_analogy: bool = False


_MATERIALS = (
    Material(MaterialId.ASTM_A36, "ASTM A36", Family.CARBON_STEEL, d1_1_category_a=True),
    Material(MaterialId.ASTM_A572_50, "ASTM A572 Gr. 50", Family.CARBON_STEEL),
    Material(MaterialId.ASTM_A53_B, "ASTM A53 Gr. B", Family.CARBON_STEEL, d1_1_category_a=True),
    Material(MaterialId.ASTM_A106_B, "ASTM A106 Gr. B", Family.CARBON_STEEL, d1_1_by_analogy=True),
    Material(MaterialId.ASTM_A514, "ASTM A514 (templado y revenido)", Family.QUENCHED_TEMPERED),
    Material(MaterialId.AISI_1045, "AISI 1045", Family.MEDIUM_CARBON),
    Material(MaterialId.AISI_4140, "AISI 4140", Family.LOW_ALLOY),
    Material(MaterialId.SS_304L, "Acero inoxidable 304L", Family.STAINLESS),
    Material(MaterialId.SS_316L, "Acero inoxidable 316L", Family.STAINLESS),
    Material(MaterialId.AL_6061_T6, "Aluminio 6061-T6", Family.ALUMINIUM),
    Material(MaterialId.AL_5083, "Aluminio 5083", Family.ALUMINIUM),
    Material(MaterialId.FUNDICION_GRIS, "Fundición gris", Family.CAST_IRON),
)

MATERIALS: Dict[MaterialId, Material] = {m.id: m for m in _MATERIALS}


# --- 2.1 Carbon steel preheat (AWS D1.1 via UFC 3-320-01A), degrees C -------------


@dataclass(frozen=True)
class PreheatRow:
    #: Table band id, verbatim from the research document's boundaries.
    band: str
    #: Inclusive upper thickness bound in mm (None = open-ended).
    upper_mm: Optional[float]
    cat_a_c: float  # SMAW without low hydrogen
    cat_b_c: float  # SMAW low hydrogen, GMAW, FCAW, SAW


D1_1_TABLE: Tuple[PreheatRow, ...] = (
    PreheatRow("<=19", 19.0, 0.0, 0.0),
    PreheatRow(">19 to 38", 38.0, 66.0, 10.0),
    PreheatRow(">38 to 63.5", 63.5, 107.0, 66.0),
    PreheatRow(">63.5", None, 150.0, 107.0),
)
#: The table starts at 3 mm; thinner material is outside it.
D1_1_MIN_THICKNESS_MM = 3.0
#: Footnote: below 0 C base metal is heated to at least 21 C and kept there.
D1_1_COLD_BASE_THRESHOLD_C = 0.0
D1_1_COLD_BASE_MIN_C = 21.0

# --- 2.2 Other materials ---------------------------------------------------------

#: A514 (secondary): (inclusive upper bound mm, minimum preheat C); none above.
A514_PREHEAT_STEPS: Tuple[Tuple[float, float], ...] = (
    (19.0, 10.0),
    (38.0, 52.0),
    (63.5, 79.0),
)
A514_MAX_THICKNESS_MM = 63.5
A514_INTERPASS_MAX_C = 200.0

AISI_1045_PREHEAT_MIN_C = 200.0
AISI_4140_PREHEAT_MIN_C = 350.0  # Kobelco; the conservative of the two sources
AISI_4140_ALT_PREHEAT_C = (204.0, 316.0)  # The Fabricator

STAINLESS_INTERPASS_MAX_C = 150.0

ALUMINIUM_LIMIT_C = 120.0
ALUMINIUM_LIMIT_MINUTES = 15.0

CAST_IRON_ROOM_TEMP_MAX_MM = 6.0
CAST_IRON_PREHEAT_C = (300.0, 330.0)  # TWI
CAST_IRON_ESAB_PREHEAT_C = 250.0  # ESAB admits cold welding or about 250 C

#: Known maximum interpass temperature by family (C), from the limits above.
#: Families without a documented maximum (carbon steel, 1045, 4140, cast iron) are absent.
INTERPASS_MAX_BY_FAMILY: Dict[Family, float] = {
    Family.ALUMINIUM: ALUMINIUM_LIMIT_C,
    Family.STAINLESS: STAINLESS_INTERPASS_MAX_C,
    Family.QUENCHED_TEMPERED: A514_INTERPASS_MAX_C,
}

# --- Selection cut-offs ----------------------------------------------------------

#: E6013 only for static load up to this thickness (trade practice, 2.3).
E6013_MAX_THICKNESS_MM = 6.0
#: SMAW electrode diameter by thickness (secondary, 2.6): below 3.2 mm -> 2.4,
#: 3.2 to 6.4 mm -> 3.2, above -> 4.0.
SMAW_DIAMETER_SMALL_BELOW_MM = 3.2
SMAW_DIAMETER_LARGE_ABOVE_MM = 6.4
SMAW_DIAMETERS = (2.4, 3.2, 4.0)

# --- Input sanity bounds (not welding data) -------------------------------------

MAX_THICKNESS_MM = 300.0
MIN_BASE_TEMP_C = -80.0
#: High enough to state a base metal above the interpass maximum of aluminium
#: (120 C), stainless (150 C) and A514 (200 C), so those warnings can be reached.
MAX_BASE_TEMP_C = 400.0


__all__ = [
    "A514_INTERPASS_MAX_C",
    "A514_MAX_THICKNESS_MM",
    "A514_PREHEAT_STEPS",
    "AISI_1045_PREHEAT_MIN_C",
    "AISI_4140_ALT_PREHEAT_C",
    "AISI_4140_PREHEAT_MIN_C",
    "ALUMINIUM_LIMIT_C",
    "ALUMINIUM_LIMIT_MINUTES",
    "CAST_IRON_ESAB_PREHEAT_C",
    "CAST_IRON_PREHEAT_C",
    "CAST_IRON_ROOM_TEMP_MAX_MM",
    "CONTAMINANTS",
    "D1_1_COLD_BASE_MIN_C",
    "D1_1_COLD_BASE_THRESHOLD_C",
    "D1_1_MIN_THICKNESS_MM",
    "D1_1_TABLE",
    "E6013_MAX_THICKNESS_MM",
    "INTERPASS_MAX_BY_FAMILY",
    "LOAD_LABELS",
    "MATERIALS",
    "MAX_BASE_TEMP_C",
    "MAX_THICKNESS_MM",
    "MIN_BASE_TEMP_C",
    "SMAW_DIAMETERS",
    "SMAW_DIAMETER_LARGE_ABOVE_MM",
    "SMAW_DIAMETER_SMALL_BELOW_MM",
    "STAINLESS_INTERPASS_MAX_C",
    "Family",
    "Load",
    "Material",
    "MaterialId",
    "PreheatRow",
]
