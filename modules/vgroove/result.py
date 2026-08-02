"""Module B result contract and the NO MEDIBLE cause vocabulary.

Design reference: `Interfaces / Contracts` and `Module B Pipeline` steps 11-12.

RECHAZADO AND NO MEDIBLE ARE NEVER CONFLATED
--------------------------------------------
* **NO MEDIBLE** — no measurement could be produced. Always carries a ``cause``,
  always has empty ``fired_rules`` and ``None`` for every measured field.
* **RECHAZADO** — a real measurement that falls outside an AWS D1.1 range.
  Always carries at least one fired rule, always ``cause is None``, and always
  reports the values that were measured.
* **APROBADO** — a real measurement inside every range; no cause, no rules.

The constructors below make the invalid states unrepresentable in practice:
:func:`no_medible` cannot carry measurements and :func:`measured` cannot carry a
cause.

Field set is load-bearing downstream: Slice 2 persists ``verdict``,
``fired_rules`` and ``cause`` into `measurements`, Slice 3a serialises the whole
dataclass as the `POST /vgroove` response, Slice 4a renders ``cause`` verbatim in
the guided-recapture UI. Do not rename, reorder or drop fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


class Verdict:
    """Verdict vocabulary, identical to Module A's (shared by the fichas)."""

    APROBADO = "APROBADO"
    RECHAZADO = "RECHAZADO"
    NO_MEDIBLE = "NO MEDIBLE"


#: The five NO MEDIBLE branches of Module B's decision tree, in evaluation
#: order. These exact strings reach the operator and `measurements.cause`.
CAUSE_IMAGE_BLURRY = "image blurry"
CAUSE_REFERENCE_OBJECT_NOT_FOUND = "reference object not found"
CAUSE_INSUFFICIENT_RESOLUTION = "insufficient resolution"
CAUSE_BEVEL_VERTEX_NOT_VISIBLE = "bevel vertex not visible"
CAUSE_ROOT_FACE_EDGES_NOT_FOUND = "root-face edges not found"

NO_MEDIBLE_CAUSES = (
    CAUSE_IMAGE_BLURRY,
    CAUSE_REFERENCE_OBJECT_NOT_FOUND,
    CAUSE_INSUFFICIENT_RESOLUTION,
    CAUSE_BEVEL_VERTEX_NOT_VISIBLE,
    CAUSE_ROOT_FACE_EDGES_NOT_FOUND,
)


class UnsupportedBevelTypeError(ValueError):
    """Raised for a bevel type this capability does not support.

    Spec: "Single-V Scope". This is a REQUEST error — the measurement was never
    attempted and the joint was never judged — so it is explicitly distinct from
    NO MEDIBLE and is raised rather than returned as a verdict.
    """


@dataclass(frozen=True)
class VGrooveResult:
    """Outcome of a Module B measurement (pure value object, no I/O)."""

    verdict: str
    cause: Optional[str] = None
    fired_rules: List[str] = field(default_factory=list)
    angle_deg: Optional[float] = None
    root_gap_mm: Optional[float] = None
    K_px_mm: Optional[float] = None


def no_medible(cause: str, k_px_mm: Optional[float] = None) -> VGrooveResult:
    """Build a NO MEDIBLE result: a cause, no rules, no measured geometry.

    ``k_px_mm`` is retained when calibration already succeeded (it is a property
    of the capture, not of the measurement) so the recapture guidance can tell an
    operator whether the framing or the focus was the problem. Angle and gap stay
    ``None`` — nothing was measured.
    """
    if cause not in NO_MEDIBLE_CAUSES:
        raise ValueError(f"unknown NO MEDIBLE cause: {cause!r}")
    return VGrooveResult(verdict=Verdict.NO_MEDIBLE, cause=cause, K_px_mm=k_px_mm)


def measured(
    fired_rules: List[str],
    angle_deg: float,
    root_gap_mm: float,
    k_px_mm: float,
) -> VGrooveResult:
    """Build an APROBADO/RECHAZADO result: real values, never a cause."""
    return VGrooveResult(
        verdict=Verdict.RECHAZADO if fired_rules else Verdict.APROBADO,
        cause=None,
        fired_rules=list(fired_rules),
        angle_deg=float(angle_deg),
        root_gap_mm=float(root_gap_mm),
        K_px_mm=float(k_px_mm),
    )
