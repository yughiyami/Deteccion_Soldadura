"""Consumable registry: what each designation is, independent of any rule."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

SMAW = "SMAW"
GMAW = "GMAW"


@dataclass(frozen=True)
class Filler:
    designation: str
    process: str
    #: Low-hydrogen SMAW electrode (storage and re-drying advice applies).
    low_hydrogen: bool = False
    #: D1.1 preheat category for carbon steels: "A" (SMAW without low hydrogen)
    #: or "B" (low hydrogen, GMAW, FCAW, SAW). None outside the D1.1 table.
    d1_1_category: Optional[str] = None


_FILLERS = (
    Filler("E6010", SMAW, d1_1_category="A"),
    Filler("E6013", SMAW, d1_1_category="A"),
    Filler("E7018", SMAW, low_hydrogen=True, d1_1_category="B"),
    Filler("E7018-1", SMAW, low_hydrogen=True, d1_1_category="B"),
    Filler("ER70S-6", GMAW, d1_1_category="B"),
    Filler("E11018M", SMAW, low_hydrogen=True),
    Filler("E10018M", SMAW, low_hydrogen=True),
    Filler("E100XX", SMAW, low_hydrogen=True),
    Filler("E10018-D2", SMAW, low_hydrogen=True),
    Filler("E308L", SMAW),
    Filler("ER308L", GMAW),
    Filler("E316L", SMAW),
    Filler("ER316L", GMAW),
    Filler("ER4043", GMAW),
    Filler("ER5356", GMAW),
    Filler("ER5183", GMAW),
    Filler("ENi-CI", SMAW),
    Filler("ENiFe-CI", SMAW),
)

FILLERS: Dict[str, Filler] = {f.designation: f for f in _FILLERS}

__all__ = ["FILLERS", "GMAW", "SMAW", "Filler"]
