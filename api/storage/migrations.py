"""Zero-dependency schema migrations: `schema_version` + ordered SQL steps.

Design: ADR "Migrations" — a `schema_version` table plus ordered, idempotent SQL
steps, rather than Alembic, for a handful of tables.

Adding a migration
------------------
1. Write the SQL (idempotent: `CREATE TABLE IF NOT EXISTS`, `ALTER TABLE` guarded
   by a column check, ...).
2. Append a :class:`Migration` with the NEXT version number to
   :data:`MIGRATIONS`. Never renumber or edit an already-released step — the
   applied version is recorded per row in `schema_version`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Tuple

from .db import Database

SCHEMA_DIR = Path(__file__).resolve().parent

_SCHEMA_VERSION_DDL = """
CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER NOT NULL PRIMARY KEY,
    name        TEXT    NOT NULL,
    applied_at  TEXT    NOT NULL
)
"""


@dataclass(frozen=True)
class Migration:
    """One ordered, idempotent schema step."""

    version: int
    name: str
    sql: str


def _read(filename: str) -> str:
    return (SCHEMA_DIR / filename).read_text(encoding="utf-8")


#: Ordered migration steps. Version numbers are unique and strictly increasing.
MIGRATIONS: Tuple[Migration, ...] = (
    Migration(version=1, name="initial_schema", sql=_read("schema.sql")),
)

LATEST_VERSION = MIGRATIONS[-1].version if MIGRATIONS else 0


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_version_table(database: Database) -> None:
    with database.write() as connection:
        connection.executescript(_SCHEMA_VERSION_DDL)


def current_version(database: Database) -> int:
    """Highest applied migration version; ``0`` on a fresh database."""
    _ensure_version_table(database)
    row = database.connection().execute(
        "SELECT max(version) AS version FROM schema_version"
    ).fetchone()
    return int(row["version"] or 0)


def applied_versions(database: Database) -> List[int]:
    _ensure_version_table(database)
    rows = database.connection().execute(
        "SELECT version FROM schema_version ORDER BY version"
    )
    return [int(row["version"]) for row in rows]


def migrate(database: Database) -> List[Migration]:
    """Apply every pending step in order. Returns the steps actually applied."""
    already = set(applied_versions(database))
    applied: List[Migration] = []

    for step in MIGRATIONS:
        if step.version in already:
            continue
        with database.write() as connection:
            connection.executescript(step.sql)
            connection.execute(
                "INSERT INTO schema_version (version, name, applied_at) "
                "VALUES (?, ?, ?)",
                (step.version, step.name, _utc_now()),
            )
        applied.append(step)

    return applied


__all__ = [
    "LATEST_VERSION",
    "MIGRATIONS",
    "Migration",
    "applied_versions",
    "current_version",
    "migrate",
]
