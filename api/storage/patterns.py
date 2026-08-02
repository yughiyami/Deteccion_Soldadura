"""Golden-pattern CRUD with capture-time ArUco rejection.

Spec: `contaminant-detection` — "Golden Pattern Management" and "Statistical
Golden Pattern Signature".
Design: `Module A Pipeline` capture-time validation preamble, SQLite Schema.

Ordering invariant: :func:`create_pattern` calls
:func:`modules.contaminant.create_golden_pattern` BEFORE opening the write
transaction. A reference image without a detectable ArUco marker raises
:class:`~modules.contaminant.PatternCaptureError` and NO row is ever written —
this is a pattern-CREATION error, never a NO MEDIBLE outcome.

Pattern-creation logic is NOT reimplemented here; signature computation lives in
Module A and is serialized through :meth:`PatternSignature.to_dict`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

from modules.contaminant import create_golden_pattern
from modules.contaminant.signature import PatternSignature

from .db import Database
from .ids import new_id, validate_id

Rect = Tuple[int, int, int, int]

_COLUMNS = (
    "id, material, lote, capture_date, signature_json, recal_policy, recal_date"
)


@dataclass(frozen=True)
class PatternRecord:
    """A persisted golden pattern (the reference IMAGE is not stored in SQLite)."""

    id: str
    material: str
    lote: str
    capture_date: str
    signature: PatternSignature
    recal_policy: Optional[str] = None
    recal_date: Optional[str] = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_record(row: Any) -> PatternRecord:
    return PatternRecord(
        id=row["id"],
        material=row["material"],
        lote=row["lote"],
        capture_date=row["capture_date"],
        signature=PatternSignature.from_dict(json.loads(row["signature_json"])),
        recal_policy=row["recal_policy"],
        recal_date=row["recal_date"],
    )


def create_pattern(
    database: Database,
    *,
    reference_image: np.ndarray,
    material: str,
    lote: str,
    roi: Optional[Rect] = None,
    critical_zone: Optional[Rect] = None,
    recal_policy: Optional[str] = None,
    recal_date: Optional[str] = None,
    capture_date: Optional[str] = None,
) -> PatternRecord:
    """Validate, sign and persist a golden pattern.

    Raises :class:`modules.contaminant.PatternCaptureError` — before touching the
    database — when the reference image contains no ArUco marker.
    """
    pattern_id = new_id()

    # Capture-time gate FIRST: a rejection must leave no trace in storage.
    golden = create_golden_pattern(
        reference_image,
        roi=roi,
        critical_zone=critical_zone,
        pattern_id=pattern_id,
        material=material,
        lote=lote,
    )

    record = PatternRecord(
        id=pattern_id,
        material=material,
        lote=lote,
        capture_date=capture_date or _utc_now(),
        signature=golden.signature,
        recal_policy=recal_policy,
        recal_date=recal_date,
    )

    with database.write() as connection:
        connection.execute(
            f"INSERT INTO patterns ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                record.id,
                record.material,
                record.lote,
                record.capture_date,
                json.dumps(record.signature.to_dict()),
                record.recal_policy,
                record.recal_date,
            ),
        )
    return record


def get_pattern(database: Database, pattern_id: str) -> Optional[PatternRecord]:
    validate_id(pattern_id, "pattern_id")
    row = database.connection().execute(
        f"SELECT {_COLUMNS} FROM patterns WHERE id = ?", (pattern_id,)
    ).fetchone()
    return _to_record(row) if row is not None else None


def list_patterns(
    database: Database,
    material: Optional[str] = None,
    lote: Optional[str] = None,
) -> List[PatternRecord]:
    """Patterns matching the optional material/lote filters, newest first."""
    clauses: List[str] = []
    params: List[Any] = []
    if material is not None:
        clauses.append("material = ?")
        params.append(material)
    if lote is not None:
        clauses.append("lote = ?")
        params.append(lote)

    # Only fixed, code-owned fragments are concatenated; every VALUE is bound.
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows: Sequence[Any] = database.connection().execute(
        f"SELECT {_COLUMNS} FROM patterns{where} ORDER BY capture_date DESC, id",
        tuple(params),
    ).fetchall()
    return [_to_record(row) for row in rows]


def set_recalibration(
    database: Database,
    pattern_id: str,
    *,
    recal_policy: Optional[str] = None,
    recal_date: Optional[str] = None,
) -> Optional[PatternRecord]:
    """Record a recalibration policy/date. Returns ``None`` if unknown."""
    validate_id(pattern_id, "pattern_id")
    with database.write() as connection:
        cursor = connection.execute(
            "UPDATE patterns SET recal_policy = ?, recal_date = ? WHERE id = ?",
            (recal_policy, recal_date, pattern_id),
        )
        if cursor.rowcount == 0:
            return None
    return get_pattern(database, pattern_id)


def delete_pattern(database: Database, pattern_id: str) -> bool:
    """Delete a pattern. Returns ``True`` when a row was removed."""
    validate_id(pattern_id, "pattern_id")
    with database.write() as connection:
        cursor = connection.execute("DELETE FROM patterns WHERE id = ?", (pattern_id,))
        return cursor.rowcount > 0


__all__ = [
    "PatternRecord",
    "create_pattern",
    "delete_pattern",
    "get_pattern",
    "list_patterns",
    "set_recalibration",
]
