"""`fichas` table writes — the generated-report history (Slice 4b).

Spec: `welding-inspection` — "Technical Report Generation" ("a stored history of
fichas in SQLite"); `inspection-api` — "Ficha Generation Endpoint".
Design: SQLite Schema, `fichas(joint_id, created_at, pdf_path, payload_json)`.

Slice 2 created the table and deliberately left it empty: "Task 2.1 asks only for
the schema; Slice 4b owns the writes." This module is that owner.

`joint_id` is the PRIMARY KEY, so a joint has exactly one current ficha and
re-requesting the PDF UPSERTs rather than accumulating near-duplicate rows. The
audit trail lives in `measurements` (append-only, one row per inspection
including every NO MEDIBLE and its cause) — the ficha is a rendering OF that
trail, so versioning it here would duplicate history, not preserve it. The
`payload_json` snapshot is what makes the regenerated document reproducible.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

from .db import Database
from .ids import validate_id

_COLUMNS = "joint_id, created_at, pdf_path, payload_json"

_UPSERT_SQL = f"""
INSERT INTO fichas ({_COLUMNS})
VALUES (?, ?, ?, ?)
ON CONFLICT(joint_id) DO UPDATE SET
    created_at   = excluded.created_at,
    pdf_path     = excluded.pdf_path,
    payload_json = excluded.payload_json
"""


@dataclass(frozen=True)
class FichaRecord:
    """A persisted ficha row."""

    joint_id: str
    created_at: str
    pdf_path: Optional[str]
    payload_json: str

    @property
    def payload(self) -> Any:
        return json.loads(self.payload_json)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_record(row: Any) -> FichaRecord:
    return FichaRecord(
        joint_id=row["joint_id"],
        created_at=row["created_at"],
        pdf_path=row["pdf_path"],
        payload_json=row["payload_json"],
    )


def save_ficha(
    database: Database,
    *,
    joint_id: str,
    payload: Mapping[str, Any],
    pdf_path: Optional[str] = None,
    created_at: Optional[str] = None,
) -> FichaRecord:
    """Insert or refresh the joint's ficha row."""
    validate_id(joint_id, "joint_id")

    record = FichaRecord(
        joint_id=joint_id,
        created_at=created_at or _utc_now(),
        pdf_path=None if pdf_path is None else str(pdf_path),
        payload_json=json.dumps(payload, ensure_ascii=False),
    )
    with database.write() as connection:
        connection.execute(
            _UPSERT_SQL,
            (record.joint_id, record.created_at, record.pdf_path, record.payload_json),
        )
    return record


def get_ficha(database: Database, joint_id: str) -> Optional[FichaRecord]:
    validate_id(joint_id, "joint_id")
    row = database.connection().execute(
        f"SELECT {_COLUMNS} FROM fichas WHERE joint_id = ?", (joint_id,)
    ).fetchone()
    return _to_record(row) if row is not None else None


__all__ = ["FichaRecord", "get_ficha", "save_ficha"]
