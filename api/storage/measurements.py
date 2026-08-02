"""Measurement persistence, provenance tagging, and the module-result adapter.

Spec: `measurement-recovery` — "Provenance Tracking".
Design: SQLite Schema (`measurements`), `Interfaces / Contracts`.

`ContaminantResult` and `VGrooveResult` deliberately are NOT the same dataclass:
Module A reports area percentages, Module B reports angle/gap/K. They DO share
the three fields the storage layer treats uniformly — ``verdict``, ``cause`` and
``fired_rules`` — so :func:`adapt_result` projects either dataclass onto one
`measurements` row, keeping the module-specific numbers in ``value_json``.
Adding a third module means adding one entry to :data:`_KIND_BY_TYPE` and one to
:data:`VALUE_FIELDS`, not branching at every call site.

Only pure result modules are imported here (`modules.*.result`), never the
package `__init__`, so persistence does not drag OpenCV into its import graph.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence

from modules.contaminant.result import ContaminantResult
from modules.contaminant.result import Verdict as _Verdict
from modules.vgroove.result import VGrooveResult

from .db import Database
from .ids import new_id, validate_id

#: Provenance vocabulary (mirrors the `measurements.provenance` CHECK).
PROVENANCE_AUTO = "auto"
PROVENANCE_MANUAL = "manual"
PROVENANCES = (PROVENANCE_AUTO, PROVENANCE_MANUAL)

#: Measurement kinds (mirrors the `measurements.kind` CHECK).
KIND_CONTAMINANT = "contaminant"
KIND_VGROOVE = "vgroove"
KINDS = (KIND_CONTAMINANT, KIND_VGROOVE)

VERDICTS = (_Verdict.APROBADO, _Verdict.RECHAZADO, _Verdict.NO_MEDIBLE)

#: Module-specific fields captured in `value_json`, per kind.
VALUE_FIELDS: Dict[str, tuple] = {
    KIND_CONTAMINANT: ("global_area_pct", "critical_area_pct"),
    KIND_VGROOVE: ("angle_deg", "root_gap_mm", "K_px_mm"),
}

_KIND_BY_TYPE = {
    ContaminantResult: KIND_CONTAMINANT,
    VGrooveResult: KIND_VGROOVE,
}

_COLUMNS = (
    "id, joint_id, kind, provenance, value_json, verdict, fired_rules, "
    "cause, created_at"
)


class UnsupportedResultError(TypeError):
    """Raised for a result object no module adapter knows how to persist."""


@dataclass(frozen=True)
class AdaptedMeasurement:
    """A module result projected onto the uniform `measurements` row shape."""

    kind: str
    verdict: str
    cause: Optional[str]
    fired_rules: List[str]
    value: Dict[str, Any]


@dataclass(frozen=True)
class MeasurementRecord:
    """A persisted measurement row."""

    id: str
    joint_id: str
    kind: str
    provenance: str
    value: Dict[str, Any]
    verdict: str
    fired_rules: List[str]
    cause: Optional[str]
    created_at: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def adapt_result(result: Any) -> AdaptedMeasurement:
    """Project a ContaminantResult or VGrooveResult onto one row shape."""
    kind = _KIND_BY_TYPE.get(type(result))
    if kind is None:
        raise UnsupportedResultError(
            f"cannot persist a result of type {type(result).__name__!r}"
        )
    return AdaptedMeasurement(
        kind=kind,
        verdict=result.verdict,
        cause=result.cause,
        fired_rules=list(result.fired_rules),
        value={field: getattr(result, field) for field in VALUE_FIELDS[kind]},
    )


def _validate_enum(value: str, allowed: Sequence[str], label: str) -> str:
    if value not in allowed:
        raise ValueError(f"unknown {label}: {value!r} (expected one of {allowed})")
    return value


def _insert(
    database: Database,
    *,
    measurement_id: str,
    joint_id: str,
    kind: str,
    provenance: str,
    value: Mapping[str, Any],
    verdict: str,
    fired_rules: Sequence[str],
    cause: Optional[str],
) -> MeasurementRecord:
    record = MeasurementRecord(
        id=measurement_id,
        joint_id=joint_id,
        kind=kind,
        provenance=provenance,
        value=dict(value),
        verdict=verdict,
        fired_rules=list(fired_rules),
        cause=cause,
        created_at=_utc_now(),
    )
    with database.write() as connection:
        connection.execute(
            f"INSERT INTO measurements ({_COLUMNS}) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.id,
                record.joint_id,
                record.kind,
                record.provenance,
                json.dumps(record.value),
                record.verdict,
                json.dumps(record.fired_rules),
                record.cause,
                record.created_at,
            ),
        )
    return record


def record_measurement(
    database: Database,
    *,
    joint_id: str,
    result: Any,
    provenance: str = PROVENANCE_AUTO,
    measurement_id: Optional[str] = None,
) -> MeasurementRecord:
    """Persist a CV-module result. Provenance defaults to ``auto``."""
    validate_id(joint_id, "joint_id")
    _validate_enum(provenance, PROVENANCES, "provenance")
    adapted = adapt_result(result)

    return _insert(
        database,
        measurement_id=(
            validate_id(measurement_id, "measurement_id")
            if measurement_id is not None
            else new_id()
        ),
        joint_id=joint_id,
        kind=adapted.kind,
        provenance=provenance,
        value=adapted.value,
        verdict=adapted.verdict,
        fired_rules=adapted.fired_rules,
        cause=adapted.cause,
    )


def record_manual_measurement(
    database: Database,
    *,
    joint_id: str,
    kind: str,
    verdict: str,
    fired_rules: Sequence[str],
    value: Mapping[str, Any],
    cause: Optional[str] = None,
    measurement_id: Optional[str] = None,
) -> MeasurementRecord:
    """Persist an inspector-entered measurement with ``manual`` provenance.

    The caller is responsible for having applied the AWS D1.1 acceptance rules;
    :func:`api.storage.recovery.submit_manual_entry` is the supported entry point
    and does exactly that.
    """
    validate_id(joint_id, "joint_id")
    _validate_enum(kind, KINDS, "kind")
    _validate_enum(verdict, VERDICTS, "verdict")

    return _insert(
        database,
        measurement_id=(
            validate_id(measurement_id, "measurement_id")
            if measurement_id is not None
            else new_id()
        ),
        joint_id=joint_id,
        kind=kind,
        provenance=PROVENANCE_MANUAL,
        value=value,
        verdict=verdict,
        fired_rules=fired_rules,
        cause=cause,
    )


def _to_record(row: Any) -> MeasurementRecord:
    return MeasurementRecord(
        id=row["id"],
        joint_id=row["joint_id"],
        kind=row["kind"],
        provenance=row["provenance"],
        value=json.loads(row["value_json"]),
        verdict=row["verdict"],
        fired_rules=json.loads(row["fired_rules"]),
        cause=row["cause"],
        created_at=row["created_at"],
    )


def get_measurement(
    database: Database, measurement_id: str
) -> Optional[MeasurementRecord]:
    validate_id(measurement_id, "measurement_id")
    row = database.connection().execute(
        f"SELECT {_COLUMNS} FROM measurements WHERE id = ?", (measurement_id,)
    ).fetchone()
    return _to_record(row) if row is not None else None


def list_measurements(database: Database, joint_id: str) -> List[MeasurementRecord]:
    """Every measurement of one joint, oldest first (audit-trail order)."""
    validate_id(joint_id, "joint_id")
    rows = database.connection().execute(
        f"SELECT {_COLUMNS} FROM measurements WHERE joint_id = ? "
        "ORDER BY created_at, id",
        (joint_id,),
    ).fetchall()
    return [_to_record(row) for row in rows]


__all__ = [
    "KINDS",
    "KIND_CONTAMINANT",
    "KIND_VGROOVE",
    "PROVENANCES",
    "PROVENANCE_AUTO",
    "PROVENANCE_MANUAL",
    "VALUE_FIELDS",
    "VERDICTS",
    "AdaptedMeasurement",
    "MeasurementRecord",
    "UnsupportedResultError",
    "adapt_result",
    "get_measurement",
    "list_measurements",
    "record_manual_measurement",
    "record_measurement",
]
