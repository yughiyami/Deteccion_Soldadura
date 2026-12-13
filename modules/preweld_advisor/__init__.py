"""Rule-based PRE-WELD ADVISORY: consumable, parameters, preheat and process advice.

Public API::

    from modules.preweld_advisor import recommend
    rec = recommend("astm_a36", "dinamica", 10.0, base_metal_temp_c=5.0)

Pure stdlib (no FastAPI, no OpenCV). ``ValueError`` signals invalid input.

Advisory only
-------------
The output never replaces a qualified WPS or the consumable's data sheet; a
wrong number here is a safety problem, so:

* every number comes from ``docs/investigacion_fase2.md`` section 2 and carries
  its confidence (``verificado`` / ``secundario`` / ``practica_general``) and
  source ids (see ``sources.py``);
* where the document has no data the value is ``None`` with an explicit Spanish
  reason, never interpolated or extrapolated silently. The two declared
  approximations are the fallback electrode diameter (E6010 at 4.0 mm) and the
  nearest tabulated aluminium thickness; both are named in the notes;
* preheat is computed per consumable option, because AWS D1.1 categories A
  (SMAW without low hydrogen) and B (low hydrogen, GMAW) differ.

Layout: ``catalog.py`` and ``electrical.py`` are data, ``selection.py`` /
``preheat.py`` / ``parameters.py`` / ``advice.py`` are rules, ``rules.py``
validates and assembles, ``result.py`` is the frozen result contract.
"""

from __future__ import annotations

from .catalog import (
    CONTAMINANTS,
    LOAD_LABELS,
    MATERIALS,
    MAX_BASE_TEMP_C,
    MAX_THICKNESS_MM,
    MIN_BASE_TEMP_C,
    Family,
    Load,
    Material,
    MaterialId,
)
from .result import (
    D1_1_EDITION_CAVEAT,
    DISCLAIMER,
    NO_DATA_REASON,
    AdviceItem,
    ConsumableOption,
    Measure,
    PreheatAdvice,
    Recommendation,
    Severity,
    WeldParameters,
)
from .rules import recommend
from .sources import SOURCES, Confidence, Source

__all__ = [
    "CONTAMINANTS",
    "D1_1_EDITION_CAVEAT",
    "DISCLAIMER",
    "LOAD_LABELS",
    "MATERIALS",
    "MAX_BASE_TEMP_C",
    "MAX_THICKNESS_MM",
    "MIN_BASE_TEMP_C",
    "NO_DATA_REASON",
    "SOURCES",
    "AdviceItem",
    "Confidence",
    "ConsumableOption",
    "Family",
    "Load",
    "Material",
    "MaterialId",
    "Measure",
    "PreheatAdvice",
    "Recommendation",
    "Severity",
    "Source",
    "WeldParameters",
    "recommend",
]
