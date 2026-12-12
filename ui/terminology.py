"""NDT terminology for the operator (docs/investigacion_fase2.md, section 3).

Indication = a test response. Discontinuity = an interruption of the material.
Defect = a discontinuity that fails an acceptance criterion. The model output
is only ever the first two: no acceptance criterion is evaluated on it, so this
module never names it a "defecto".

Pure: no Streamlit, no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

KIND_INDICATION = "indication"  # weld discontinuity with (or without) an ISO code
KIND_NO_INDICATION = "no_indication"  # the model says the bead is clean
KIND_SURFACE = "surface"  # rolled-sheet surface class (GC10-DET)
KIND_UNKNOWN = "unknown"  # a class this table does not know: shown verbatim

#: Shown once per detection panel, next to the raw model output.
INDICATION_NOTE = (
    "Salida directa del modelo: indicaciones o discontinuidades. "
    "No se evaluó ningún criterio de aceptación."
)


@dataclass(frozen=True)
class Term:
    term: str
    iso: Optional[str]
    kind: str

    @property
    def iso_display(self) -> str:
        if self.kind == KIND_NO_INDICATION:
            return "No aplica"
        return self.iso or "Sin código"


def _weld(term: str, iso: Optional[str] = None) -> Term:
    return Term(term, iso, KIND_INDICATION)


def _surface(term: str) -> Term:
    return Term(term, None, KIND_SURFACE)


_CLEAN_BEAD = Term("Cordón sin indicaciones", None, KIND_NO_INDICATION)
_BAD_WELDING = _weld("Discontinuidad morfológica")

#: ISO 6520-1 numbers as read in ISO 5817:2023 (research doc, section 3).
_TABLE: Dict[str, Term] = {
    "Bad Welding": _BAD_WELDING,
    "Crack": _weld("Fisura", "100"),
    "Excess Reinforcement": _weld("Exceso de metal de soldadura", "502"),
    "Good Welding": _CLEAN_BEAD,
    "Porosity": _weld("Porosidad", "2011 / 2012"),
    "Spatters": _weld("Salpicaduras", "602"),
    "Undercut": _weld("Mordedura", "5011 / 5012"),
    # GC10-DET rolled-sheet surface classes: no ISO 6520-1 code.
    "Punching": _surface("Punzonado"),
    "Weld_line": _surface("Línea de soldadura"),
    "Crescent_gap": _surface("Hendidura en media luna"),
    "Water_spot": _surface("Mancha de agua"),
    "Oil_spot": _surface("Mancha de aceite"),
    "Silk_spot": _surface("Mancha de seda"),
    "Inclusion": _surface("Inclusión"),
    "Rolled_pit": _surface("Picadura de laminación"),
    "Crease": _surface("Pliegue"),
    "Waist_folding": _surface("Pliegue de cintura"),
    # Names of the retrained weld corpus (training/configs/weld.yaml).
    "Bad Weld": _BAD_WELDING,
    "Good Weld": _CLEAN_BEAD,
}

_LOOKUP = {name.casefold(): term for name, term in _TABLE.items()}


def describe(class_name: str) -> Term:
    """The on-screen term of a model class; unknown classes pass through."""
    found = _LOOKUP.get(str(class_name).strip().casefold())
    if found is not None:
        return found
    return Term(str(class_name), None, KIND_UNKNOWN)


def is_indication(class_name: str) -> bool:
    """False only for the clean-bead class; unknown classes are never dropped."""
    return describe(class_name).kind != KIND_NO_INDICATION


_COLOR_VERDICTS = {
    "OXIDO": "Óxido",
    "ACEITE": "Aceite",
    "NO CONCLUYENTE": "No concluyente",
}


def color_verdict_label(verdict: str) -> str:
    return _COLOR_VERDICTS.get(verdict, verdict)


_ENGINES = {
    "onnx": "ONNX Runtime",
    "pt": "PyTorch",
    "placeholder": "Sin modelo (marcador)",
}


def engine_label(backend: str) -> str:
    return _ENGINES.get(backend, backend)


__all__ = [
    "INDICATION_NOTE",
    "KIND_INDICATION",
    "KIND_NO_INDICATION",
    "KIND_SURFACE",
    "KIND_UNKNOWN",
    "Term",
    "color_verdict_label",
    "describe",
    "engine_label",
    "is_indication",
]
