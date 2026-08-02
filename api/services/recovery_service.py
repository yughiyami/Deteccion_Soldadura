"""Guided recapture and manual entry — HTTP-side orchestration only.

Spec: `measurement-recovery` — "Recapture Attempt Limit", "Manual Inspector
Entry", "Guided Recapture on NO MEDIBLE".

ALL policy lives in `api.storage.recovery` (Slice 2): the 3-attempt limit, the
atomic counter, the unlock flag, the 409 on a locked manual entry, and the reuse
of the same AWS D1.1 acceptance rules for inspector-entered values. This module
only re-runs the right CV module for an existing measurement and forwards the
outcome; it never re-derives a threshold.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Tuple

import numpy as np

from api.services import inspection_service
from api.settings import Settings
from api.storage import Database
from api.storage import measurements as measurements_store
from api.storage import recovery as recovery_store
from api.storage.ids import validate_id
from modules.contaminant.result import Verdict

Rect = Tuple[int, int, int, int]


class MissingRecaptureInputError(ValueError):
    """The re-run needs an input the request did not carry."""

    http_status = 422


@dataclass(frozen=True)
class AttemptOutcome:
    """Result of one recapture attempt plus the resulting recovery state."""

    state: recovery_store.RecaptureState
    verdict: str
    inspection: Optional[inspection_service.Inspection] = None


def record_attempt(
    database: Database,
    settings: Settings,
    measurement_id: str,
    *,
    capture: np.ndarray,
    pattern_id: Optional[str] = None,
    bbox: Optional[Rect] = None,
) -> AttemptOutcome:
    """Re-run the module behind ``measurement_id`` with a fresh capture.

    A NO MEDIBLE re-run increments the attempt counter and stores the module's
    cause verbatim. A measurable re-run persists a NEW measurement (the original
    NO MEDIBLE row is kept for the audit trail) and leaves the counter alone.
    """
    validate_id(measurement_id, "measurement_id")
    original = measurements_store.get_measurement(database, measurement_id)
    if original is None:
        raise recovery_store.MeasurementNotFoundError(measurement_id)

    if original.kind == measurements_store.KIND_CONTAMINANT:
        if not pattern_id:
            raise MissingRecaptureInputError(
                "pattern_id is required to retry a contaminant measurement"
            )
        inspection = inspection_service.inspect_contaminant(
            database,
            settings,
            capture=capture,
            pattern_id=pattern_id,
            joint_id=original.joint_id,
        )
    else:
        if bbox is None:
            raise MissingRecaptureInputError(
                "a bounding box is required to retry a vgroove measurement"
            )
        inspection = inspection_service.inspect_vgroove(
            database, capture=capture, bbox=bbox, joint_id=original.joint_id
        )

    verdict = inspection.result.verdict
    if verdict != Verdict.NO_MEDIBLE:
        return AttemptOutcome(
            state=recovery_store.get_state(database, measurement_id),
            verdict=verdict,
            inspection=inspection,
        )

    state = recovery_store.record_failed_attempt(
        database, measurement_id, inspection.result.cause
    )
    return AttemptOutcome(state=state, verdict=verdict)


def submit_manual_entry(
    database: Database, measurement_id: str, value: Mapping[str, Any]
) -> measurements_store.MeasurementRecord:
    """Delegate to the Slice 2 state machine (404 / 409 / ValueError bubble up)."""
    return recovery_store.submit_manual_entry(
        database, measurement_id, value=value
    )


__all__ = [
    "AttemptOutcome",
    "MissingRecaptureInputError",
    "record_attempt",
    "submit_manual_entry",
]
