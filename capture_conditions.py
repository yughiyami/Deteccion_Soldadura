"""Viewing conditions for visual testing (ISO 17637, clause 4) as a pure check.

Shared by the Streamlit client (precaution banner) and the API (PDF ficha) so the
two can never disagree about a limit. It lives at the repository root, next to
`fichas_config.py`, because the thin `ui` image may not import `api` or
`modules`. Standard library only.

The values come from the research report (docs/investigacion_proyectos_similares.md,
section 4.4), which read them from a third-party hosted copy of ISO 17637:2016.
Confirm them against the purchased standard before citing the clause externally.

THIS IS A PRECAUTION, NEVER A GATE
----------------------------------
Nothing here blocks an inspection or changes a verdict. Photographs are a
permitted way of inspecting indirectly, and a quantity the operator did not
measure is simply not judged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence

#: White-light illuminance at the surface: at least 350 lx, 500 lx recommended.
ILLUMINANCE_MIN_LX = 350.0
ILLUMINANCE_RECOMMENDED_LX = 500.0
#: Direct inspection: eye within 600 mm of the surface.
DISTANCE_MAX_MM = 600.0
#: ... at a viewing angle of at least 30 degrees.
ANGLE_MIN_DEG = 30.0

STATEMENT_PREFIX = "Condiciones de observación fuera de ISO 17637"


@dataclass(frozen=True)
class Deviation:
    field: str
    value: float
    limit: float
    message: str


def _entered(value: Any) -> Optional[float]:
    """A finite number, or ``None`` for anything that is not a reading."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _g(value: float) -> str:
    return f"{value:g}"


def evaluate(
    illuminance_lx: Any = None,
    viewing_distance_mm: Any = None,
    viewing_angle_deg: Any = None,
) -> List[Deviation]:
    """Deviations from ISO 17637 clause 4, for the quantities actually entered."""
    found: List[Deviation] = []

    lux = _entered(illuminance_lx)
    if lux is not None and lux < ILLUMINANCE_MIN_LX:
        found.append(
            Deviation(
                "illuminance_lx",
                lux,
                ILLUMINANCE_MIN_LX,
                f"Iluminancia de {_g(lux)} lx, inferior al mínimo de "
                f"{_g(ILLUMINANCE_MIN_LX)} lx (se recomiendan {_g(ILLUMINANCE_RECOMMENDED_LX)} lx)",
            )
        )

    distance = _entered(viewing_distance_mm)
    if distance is not None and distance > DISTANCE_MAX_MM:
        found.append(
            Deviation(
                "viewing_distance_mm",
                distance,
                DISTANCE_MAX_MM,
                f"Distancia de observación de {_g(distance)} mm, superior al máximo de "
                f"{_g(DISTANCE_MAX_MM)} mm",
            )
        )

    angle = _entered(viewing_angle_deg)
    if angle is not None and angle < ANGLE_MIN_DEG:
        found.append(
            Deviation(
                "viewing_angle_deg",
                angle,
                ANGLE_MIN_DEG,
                f"Ángulo de observación de {_g(angle)}°, inferior al mínimo de "
                f"{_g(ANGLE_MIN_DEG)}°",
            )
        )
    return found


def out_of_standard_statement(deviations: Sequence[Deviation]) -> Optional[str]:
    """The sentence recorded in the PDF; ``None`` when nothing deviates."""
    if not deviations:
        return None
    return f"{STATEMENT_PREFIX}: " + "; ".join(d.message for d in deviations)


__all__ = [
    "ANGLE_MIN_DEG",
    "DISTANCE_MAX_MM",
    "ILLUMINANCE_MIN_LX",
    "ILLUMINANCE_RECOMMENDED_LX",
    "STATEMENT_PREFIX",
    "Deviation",
    "evaluate",
    "out_of_standard_statement",
]
