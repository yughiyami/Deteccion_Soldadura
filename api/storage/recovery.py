"""Measurement-recovery state machine (attempt counter + manual unlock).

Spec: `measurement-recovery` — "Recapture Attempt Limit", "Manual Inspector
Entry", "Guided Recapture on NO MEDIBLE".
Design: `measurement-recovery (state machine)` and the ADR "SQLite concurrency".

TWO HARDENED INVARIANTS — do not "simplify" either of them
----------------------------------------------------------
1. **The increment is a single atomic SQL statement.** `attempts` is bumped with
   `attempts = recapture_attempts.attempts + 1` inside the statement, never by
   reading the row into Python and writing it back: under the FastAPI threadpool
   a read-then-write loses updates.
2. **The first failure has no row, so it is an UPSERT.** The FIRST NO MEDIBLE for
   a given `measurement_id` has no `recapture_attempts` row yet; a bare `UPDATE`
   would be a silent no-op and the counter would never leave zero. The statement
   is therefore `INSERT ... ON CONFLICT(measurement_id) DO UPDATE SET ...`.

Every statement uses `?` placeholders — no value is ever interpolated into SQL —
and every write runs under the process-wide lock via `Database.write()`.

Both Module A and Module B NO MEDIBLE causes drive this single state machine,
and the cause taxonomy is explicitly NON-EXHAUSTIVE: `last_cause` stores whatever
string the failing module returned, verbatim, with no closed-list check.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Tuple

from modules.contaminant import rules as contaminant_rules
from modules.contaminant.result import Verdict
from modules.vgroove import rules as vgroove_rules

from . import measurements as measurements_store
from .db import Database
from .ids import validate_id

#: Failed automated attempts required before manual inspector entry unlocks.
MAX_RECAPTURE_ATTEMPTS = 3

#: The atomic upsert. `recapture_attempts.attempts` on the right-hand side is
#: the PRE-update value, so `+ 1` is evaluated by SQLite, not by Python.
#: Parameters: (measurement_id, cause, limit, updated_at, limit).
INCREMENT_ATTEMPT_SQL = """
INSERT INTO recapture_attempts
    (measurement_id, attempts, last_cause, unlocked_manual, updated_at)
VALUES
    (?, 1, ?, CASE WHEN 1 >= ? THEN 1 ELSE 0 END, ?)
ON CONFLICT(measurement_id) DO UPDATE SET
    attempts = recapture_attempts.attempts + 1,
    last_cause = excluded.last_cause,
    unlocked_manual = CASE
        WHEN recapture_attempts.attempts + 1 >= ? THEN 1
        ELSE recapture_attempts.unlocked_manual
    END,
    updated_at = excluded.updated_at
"""

SELECT_STATE_SQL = """
SELECT measurement_id, attempts, last_cause, unlocked_manual, updated_at
FROM recapture_attempts
WHERE measurement_id = ?
"""

#: Every statement this module issues — asserted parameterized by the tests.
ALL_STATEMENTS = (INCREMENT_ATTEMPT_SQL, SELECT_STATE_SQL)


class ManualEntryLockedError(RuntimeError):
    """Manual entry attempted before the recapture attempts were exhausted.

    Carries :attr:`http_status` = 409 so the Slice 3a router can map it to an
    HTTP Conflict without re-deriving the policy.
    """

    http_status = 409

    def __init__(self, measurement_id: str, attempts: int, required_attempts: int):
        super().__init__(
            f"manual entry is locked: {attempts} of {required_attempts} "
            "recapture attempts recorded"
        )
        self.measurement_id = measurement_id
        self.attempts = attempts
        self.required_attempts = required_attempts


class MeasurementNotFoundError(LookupError):
    """Recovery was requested for a measurement that does not exist."""

    http_status = 404

    def __init__(self, measurement_id: str):
        super().__init__("no such measurement")
        self.measurement_id = measurement_id


@dataclass(frozen=True)
class RecaptureState:
    """Recovery state of one measurement. ``attempts == 0`` when no row exists."""

    measurement_id: str
    attempts: int
    last_cause: Optional[str]
    unlocked_manual: bool
    updated_at: Optional[str] = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_state(measurement_id: str, row: Any) -> RecaptureState:
    if row is None:
        return RecaptureState(
            measurement_id=measurement_id,
            attempts=0,
            last_cause=None,
            unlocked_manual=False,
        )
    return RecaptureState(
        measurement_id=row["measurement_id"],
        attempts=int(row["attempts"]),
        last_cause=row["last_cause"],
        unlocked_manual=bool(row["unlocked_manual"]),
        updated_at=row["updated_at"],
    )


def get_state(database: Database, measurement_id: str) -> RecaptureState:
    """Current recovery state; a measurement with no failures reports zero."""
    validate_id(measurement_id, "measurement_id")
    row = database.connection().execute(
        SELECT_STATE_SQL, (measurement_id,)
    ).fetchone()
    return _to_state(measurement_id, row)


def record_failed_attempt(
    database: Database, measurement_id: str, cause: Optional[str]
) -> RecaptureState:
    """Record one failed (NO MEDIBLE) attempt and return the resulting state.

    ``cause`` is stored verbatim: the taxonomy is non-exhaustive by spec.
    """
    validate_id(measurement_id, "measurement_id")
    now = _utc_now()

    with database.write() as connection:
        connection.execute(
            INCREMENT_ATTEMPT_SQL,
            (measurement_id, cause, MAX_RECAPTURE_ATTEMPTS, now,
             MAX_RECAPTURE_ATTEMPTS),
        )
        # Read back inside the same locked transaction so the returned state is
        # the one this increment produced.
        row = connection.execute(SELECT_STATE_SQL, (measurement_id,)).fetchone()
        return _to_state(measurement_id, row)


def is_manual_unlocked(database: Database, measurement_id: str) -> bool:
    return get_state(database, measurement_id).unlocked_manual


def evaluate_manual_value(
    kind: str, value: Mapping[str, Any]
) -> Tuple[str, List[str], Dict[str, Any]]:
    """Apply the SAME AWS D1.1 acceptance rules to an inspector-entered value.

    Returns ``(verdict, fired_rules, normalized_value)``. A manually entered
    measurement is a real measurement, so it is APROBADO or RECHAZADO — never
    NO MEDIBLE.
    """
    if kind == measurements_store.KIND_VGROOVE:
        required = ("angle_deg", "root_gap_mm")
        _require(kind, value, required)
        normalized = {name: float(value[name]) for name in required}
        fired = vgroove_rules.evaluate(
            normalized["angle_deg"], normalized["root_gap_mm"]
        )
    elif kind == measurements_store.KIND_CONTAMINANT:
        _require(kind, value, ("global_area_pct",))
        critical = value.get("critical_area_pct")
        normalized = {
            "global_area_pct": float(value["global_area_pct"]),
            "critical_area_pct": None if critical is None else float(critical),
        }
        fired = contaminant_rules.evaluate(
            normalized["global_area_pct"], normalized["critical_area_pct"]
        )
    else:  # pragma: no cover - guarded by measurements._validate_enum upstream
        raise ValueError(f"unknown kind: {kind!r}")

    verdict = Verdict.RECHAZADO if fired else Verdict.APROBADO
    return verdict, fired, normalized


def _require(kind: str, value: Mapping[str, Any], names: Tuple[str, ...]) -> None:
    missing = [name for name in names if value.get(name) is None]
    if missing:
        raise ValueError(
            f"manual {kind} entry requires {', '.join(names)}; "
            f"missing: {', '.join(missing)}"
        )


def submit_manual_entry(
    database: Database,
    measurement_id: str,
    *,
    value: Mapping[str, Any],
) -> "measurements_store.MeasurementRecord":
    """Record an inspector's manual value once recapture attempts are exhausted.

    Raises :class:`MeasurementNotFoundError` when the measurement is unknown and
    :class:`ManualEntryLockedError` (HTTP 409) while attempts remain.

    A NEW measurement row is written rather than overwriting the NO MEDIBLE one,
    so the ficha keeps the full diagnostic audit trail.
    """
    validate_id(measurement_id, "measurement_id")

    original = measurements_store.get_measurement(database, measurement_id)
    if original is None:
        raise MeasurementNotFoundError(measurement_id)

    state = get_state(database, measurement_id)
    if not state.unlocked_manual:
        raise ManualEntryLockedError(
            measurement_id, state.attempts, MAX_RECAPTURE_ATTEMPTS
        )

    verdict, fired_rules, normalized = evaluate_manual_value(original.kind, value)

    return measurements_store.record_manual_measurement(
        database,
        joint_id=original.joint_id,
        kind=original.kind,
        verdict=verdict,
        fired_rules=fired_rules,
        value=normalized,
    )


__all__ = [
    "ALL_STATEMENTS",
    "INCREMENT_ATTEMPT_SQL",
    "MAX_RECAPTURE_ATTEMPTS",
    "SELECT_STATE_SQL",
    "ManualEntryLockedError",
    "MeasurementNotFoundError",
    "RecaptureState",
    "evaluate_manual_value",
    "get_state",
    "is_manual_unlocked",
    "record_failed_attempt",
    "submit_manual_entry",
]
