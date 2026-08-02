"""Run a CV module and persist its result — Modules A and B, one code path.

Spec: `inspection-api` — Module A / Module B endpoints; `measurement-recovery` —
"Provenance Tracking".

Both modules are pure functions of their inputs, so this layer owns exactly the
two side effects they refuse to have: minting the `joint_id` when the client did
not carry one forward, and writing the `measurements` row with `auto`
provenance. NO MEDIBLE is a normal outcome here, not an error — it is persisted
with its cause so the ficha keeps the diagnostic audit trail.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple

import numpy as np

from api.services import pattern_service
from api.settings import Settings
from api.storage import Database, new_id
from api.storage import measurements as measurements_store
from api.storage.ids import validate_id
from modules import contaminant as contaminant_module
from modules import vgroove as vgroove_module

Rect = Tuple[int, int, int, int]


@dataclass(frozen=True)
class Inspection:
    """A module result plus the identifiers it was persisted under."""

    joint_id: str
    measurement_id: str
    result: Any


def resolve_joint_id(joint_id: Optional[str]) -> str:
    """Reuse a previously issued joint id, or mint one.

    A client may only echo back an id the server issued; anything else fails
    format validation before it reaches SQL or a filesystem path.
    """
    if joint_id is None or not str(joint_id).strip():
        return new_id()
    return validate_id(joint_id, "joint_id")


def _persist(database: Database, joint_id: str, result: Any) -> Inspection:
    record = measurements_store.record_measurement(
        database,
        joint_id=joint_id,
        result=result,
        provenance=measurements_store.PROVENANCE_AUTO,
    )
    return Inspection(joint_id=joint_id, measurement_id=record.id, result=result)


def inspect_contaminant(
    database: Database,
    settings: Settings,
    *,
    capture: np.ndarray,
    pattern_id: str,
    joint_id: Optional[str] = None,
) -> Inspection:
    pattern = pattern_service.load_golden_pattern(database, settings, pattern_id)
    result = contaminant_module.inspect(capture, pattern)
    return _persist(database, resolve_joint_id(joint_id), result)


def inspect_vgroove(
    database: Database,
    *,
    capture: np.ndarray,
    bbox: Rect,
    joint_id: Optional[str] = None,
) -> Inspection:
    result = vgroove_module.inspect(capture, bbox)
    return _persist(database, resolve_joint_id(joint_id), result)


__all__ = [
    "Inspection",
    "inspect_contaminant",
    "inspect_vgroove",
    "resolve_joint_id",
]
