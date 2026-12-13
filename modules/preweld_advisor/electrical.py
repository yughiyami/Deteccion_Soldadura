"""Electrical parameter tables (research document sections 2.4 and 2.5).

Data only. Ranges are (low, high); a ``None`` voltage or a missing diameter row
means the document has no data (never filled in from elsewhere).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

Range = Tuple[float, float]


# --- 2.4 SMAW ----------------------------------------------------------------------


@dataclass(frozen=True)
class SmawRow:
    diameter_mm: float
    amps: Range
    volts: Optional[Range] = None
    #: A single published voltage (min == max) rather than a range.
    volts_typical: bool = False
    #: Manufacturer nominal voltage published apart from ``volts`` (other source).
    volts_vendor_nominal: Optional[float] = None


@dataclass(frozen=True)
class SmawData:
    designation: str
    current: str
    amp_source_id: str
    rows: Tuple[SmawRow, ...]
    volt_source_ids: Tuple[str, ...]
    #: Diameter the UFGS voltage refers to (+/-2 V elsewhere); None = per-row data.
    volt_basis_mm: Optional[float] = None
    #: Source of ``SmawRow.volts_vendor_nominal`` and how to cite it.
    vendor_nominal_source_id: Optional[str] = None
    vendor_nominal_label: Optional[str] = None


_UFGS = ("ufgs_05090a",)

_E7018 = SmawData(
    designation="E7018",
    current="AC / DC+",
    amp_source_id="esab_7018_1_prime",
    rows=(
        # Voltage: the UFGS span (25-28 V, defined for 3.2 mm). ESAB publishes a
        # lower nominal (22.6 V at 2.4 and 3.2 mm, 23.2 V at 4.0 mm): a second,
        # separate source, kept apart in ``volts_vendor_nominal``.
        SmawRow(2.4, (80.0, 110.0), (25.0, 28.0), volts_vendor_nominal=22.6),
        SmawRow(3.2, (110.0, 140.0), (25.0, 28.0), volts_vendor_nominal=22.6),
        SmawRow(4.0, (140.0, 200.0), (25.0, 28.0), volts_vendor_nominal=23.2),
    ),
    volt_source_ids=_UFGS,
    volt_basis_mm=3.2,
    vendor_nominal_source_id="esab_7018_1_prime",
    vendor_nominal_label="ESAB 7018-1 Prime",
)

SMAW: Dict[str, SmawData] = {
    "E6010": SmawData(
        designation="E6010",
        current="DC+",
        amp_source_id="lincoln_fleetweld_5p",
        rows=(  # no data at 4.0 mm
            SmawRow(2.4, (50.0, 75.0), (28.0, 32.0)),
            SmawRow(3.2, (75.0, 125.0), (28.0, 32.0)),
        ),
        volt_source_ids=_UFGS,
        volt_basis_mm=3.2,
    ),
    "E6013": SmawData(
        designation="E6013",
        current="AC / DC−",
        amp_source_id="lincoln_omnia_46",
        rows=(
            SmawRow(2.4, (70.0, 90.0), (22.0, 26.0)),
            SmawRow(3.2, (90.0, 125.0), (22.0, 26.0)),
            SmawRow(4.0, (140.0, 190.0), (22.0, 26.0)),
        ),
        volt_source_ids=_UFGS,
        volt_basis_mm=3.2,
    ),
    "E7018": _E7018,
    # The ESAB sheet is for the 7018-1 Prime product, so the same data applies.
    "E7018-1": _E7018,
    "E308L": SmawData(
        designation="E308L",
        current="AC / DC+",
        amp_source_id="esab_ok_61_30",
        rows=(
            SmawRow(2.4, (50.0, 90.0), (31.0, 31.0), True),
            SmawRow(3.2, (70.0, 130.0), (31.0, 31.0), True),
            SmawRow(4.0, (90.0, 180.0), (32.0, 32.0), True),
        ),
        volt_source_ids=("esab_ok_61_30",),
    ),
    "E316L": SmawData(
        designation="E316L",
        current="AC / DC+",
        amp_source_id="esab_ok_63_30",
        rows=(
            SmawRow(2.4, (45.0, 90.0), (29.0, 29.0), True),
            SmawRow(3.2, (60.0, 125.0), (30.0, 30.0), True),
            SmawRow(4.0, (70.0, 190.0), (32.0, 32.0), True),
        ),
        volt_source_ids=("esab_ok_63_30",),
    ),
    "ENi-CI": SmawData(
        designation="ENi-CI",
        current="AC / DC±",
        amp_source_id="esab_ok_92_18",
        rows=(
            SmawRow(2.4, (55.0, 110.0), (21.0, 21.0), True),
            SmawRow(3.2, (80.0, 140.0), (20.0, 20.0), True),
            SmawRow(4.0, (100.0, 190.0), (19.0, 19.0), True),
        ),
        volt_source_ids=("esab_ok_92_18",),
    ),
    "ENiFe-CI": SmawData(
        designation="ENiFe-CI",
        current="AC / DC+",
        amp_source_id="esab_ok_nife_ci",
        rows=(
            SmawRow(2.4, (60.0, 100.0), (22.0, 22.0), True),
            SmawRow(3.2, (80.0, 150.0), (23.0, 23.0), True),
            SmawRow(4.0, (100.0, 200.0), (23.0, 23.0), True),
        ),
        volt_source_ids=("esab_ok_nife_ci",),
    ),
}


# --- 2.5 GMAW ----------------------------------------------------------------------


@dataclass(frozen=True)
class Er70s6Row:
    wire_mm: float
    transfer: str  # "cortocircuito" | "spray"
    gas: str
    volts: Range
    amps: Range


#: ER70S-6, DC+, Lincoln SuperArc L-56 (document order).
ER70S6_ROWS: Tuple[Er70s6Row, ...] = (
    Er70s6Row(0.8, "cortocircuito", "CO2", (17.0, 22.0), (35.0, 130.0)),
    Er70s6Row(0.9, "cortocircuito", "CO2", (18.0, 22.0), (80.0, 175.0)),
    Er70s6Row(0.9, "spray", "90/10 Ar/CO2", (23.0, 30.0), (195.0, 275.0)),
    Er70s6Row(1.2, "cortocircuito", "CO2", (19.0, 21.0), (145.0, 200.0)),
    Er70s6Row(1.2, "spray", "90/10 Ar/CO2", (27.0, 30.0), (285.0, 340.0)),
)
ER70S6_SOURCE_ID = "lincoln_superarc_l56"
ER70S6_CURRENT = "DC+"


@dataclass(frozen=True)
class HobartRow:
    wire_mm: float
    thickness_mm: float
    col_4xxx: Tuple[float, float]  # (amps, volts)
    col_5xxx: Tuple[float, float]


#: Aluminium, pure argon, DC+, typical values (Hobart).
HOBART_ROWS: Tuple[HobartRow, ...] = (
    HobartRow(0.9, 1.6, (90.0, 23.0), (100.0, 21.0)),
    HobartRow(0.9, 3.2, (130.0, 24.0), (140.0, 22.0)),
    HobartRow(0.9, 6.4, (170.0, 25.0), (180.0, 23.0)),
    HobartRow(1.2, 2.4, (110.0, 25.0), (120.0, 24.0)),
    HobartRow(1.2, 3.2, (150.0, 26.0), (160.0, 25.0)),
    HobartRow(1.2, 6.4, (190.0, 26.0), (220.0, 25.0)),
    HobartRow(1.2, 9.5, (220.0, 27.0), (230.0, 25.0)),
    HobartRow(1.6, 6.4, (200.0, 26.0), (210.0, 24.0)),
    HobartRow(1.6, 9.5, (230.0, 27.0), (240.0, 25.0)),
    HobartRow(1.6, 12.7, (260.0, 28.0), (270.0, 26.0)),
    HobartRow(1.6, 19.1, (280.0, 29.0), (290.0, 27.0)),
    HobartRow(1.6, 25.4, (300.0, 30.0), (310.0, 28.0)),
)
HOBART_SOURCE_ID = "hobart_maxal_4043"
HOBART_GAS = "Ar puro"
HOBART_CURRENT = "DC+"

__all__ = [
    "ER70S6_CURRENT",
    "ER70S6_ROWS",
    "ER70S6_SOURCE_ID",
    "HOBART_CURRENT",
    "HOBART_GAS",
    "HOBART_ROWS",
    "HOBART_SOURCE_ID",
    "SMAW",
    "Er70s6Row",
    "HobartRow",
    "SmawData",
    "SmawRow",
]
