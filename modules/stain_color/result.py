"""Result contract of the stain colour filter.

Verdict strings follow the Spanish vocabulary of the other modules
(``APROBADO`` / ``NO MEDIBLE``). A ``NO CONCLUYENTE`` result always carries a
``cause``; a conclusive one never does.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


class Verdict:
    OXIDO = "OXIDO"
    ACEITE = "ACEITE"
    NO_CONCLUYENTE = "NO CONCLUYENTE"


PATTERN_IRIDESCENT = "iridiscente"
PATTERN_DARK = "oscuro"

CAUSE_NO_COLOR = (
    "La imagen no contiene información de color (escala de grises); "
    "no es posible distinguir óxido de aceite."
)
CAUSE_BAD_BOX = "El recuadro de detección es inválido o queda fuera de la imagen."
CAUSE_FEW_PIXELS = (
    "El recuadro tiene menos de {minimum} píxeles utilizables "
    "(área mínima o reflejos especulares)."
)
CAUSE_NO_REFERENCE = (
    "No hay referencia local del acero (anillo con menos de {minimum} píxeles "
    "válidos); no se puede evaluar el oscurecimiento propio del aceite."
)

CAVEAT_MAGNETITE = (
    "La magnetita (óxido negro) es oscura y casi neutra: el color por sí solo "
    "no permite excluirla."
)
CAVEAT_PROVISIONAL = (
    "Evidencia de color únicamente; umbrales provisionales, sin calibrar con "
    "fotos reales."
)
CAVEAT_NO_REFERENCE = (
    "Sin referencia local del acero: un tinte cálido de iluminación no puede "
    "descartarse. " + CAVEAT_PROVISIONAL
)
CAVEAT_IRIDESCENT = (
    "Los colores de revenido junto al cordón, los reflejos y los recubrimientos "
    "producen el mismo aspecto iridiscente. "
    + CAVEAT_PROVISIONAL
)


def _finite(value: Any) -> Optional[float]:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


@dataclass(frozen=True)
class StainColorMetrics:
    """Numbers behind the verdict. Every float is finite or ``None``."""

    rust_fraction: Optional[float] = None
    delta_l: Optional[float] = None  # box median L* minus ring median L*
    delta_chroma: Optional[float] = None  # box median chroma minus ring's
    median_chroma: Optional[float] = None
    hue_variance: Optional[float] = None  # circular, 1 - R
    valid_pixels: int = 0
    reference_available: bool = False
    color_spread_image: Optional[float] = None  # information only: strided image percentile
    color_spread_box: Optional[float] = None  # gate: smoothed box percentile
    color_spread_local: Optional[float] = None  # gate: smoothed box + ring percentile

    @classmethod
    def build(cls, **values: Any) -> "StainColorMetrics":
        cleaned = {
            key: (value if key in ("valid_pixels", "reference_available") else _finite(value))
            for key, value in values.items()
        }
        if "valid_pixels" in cleaned:
            cleaned["valid_pixels"] = int(cleaned["valid_pixels"])
        if "reference_available" in cleaned:
            cleaned["reference_available"] = bool(cleaned["reference_available"])
        return cls(**cleaned)


@dataclass(frozen=True)
class StainColorResult:
    verdict: str
    cause: Optional[str] = None
    caveat: Optional[str] = None
    pattern: Optional[str] = None
    metrics: StainColorMetrics = StainColorMetrics()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def inconclusive(
    cause: str, metrics: Optional[StainColorMetrics] = None
) -> StainColorResult:
    return StainColorResult(
        verdict=Verdict.NO_CONCLUYENTE,
        cause=cause,
        metrics=metrics if metrics is not None else StainColorMetrics(),
    )
