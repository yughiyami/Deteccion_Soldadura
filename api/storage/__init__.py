"""SQLite persistence layer (Slice 2).

Layout::

    schema.sql       versioned DDL, applied by migrations.py
    db.py            connection factory: WAL + busy_timeout + write lock
    migrations.py    schema_version table + ordered idempotent steps
    ids.py           server-side UUID minting and strict format validation
    patterns.py      golden-pattern CRUD (capture-time ArUco rejection)
    measurements.py  measurement writes, provenance, module-result adapter
    fichas.py        generated-report history (one current ficha per joint)
    recovery.py      recapture attempt counter + manual-entry unlock (409)

Two rules hold everywhere in this package:

* every write goes through :meth:`api.storage.db.Database.write`, which holds a
  process-wide ``threading.Lock`` (see the SQLite concurrency ADR); and
* every SQL statement binds values with ``?`` placeholders — values are never
  interpolated into SQL, and identifiers are validated before any path or query
  use.
"""

from __future__ import annotations

from .db import DEFAULT_BUSY_TIMEOUT_MS, WRITE_LOCK, Database
from .ids import InvalidIdentifierError, new_id, validate_id
from .migrations import LATEST_VERSION, current_version, migrate

__all__ = [
    "DEFAULT_BUSY_TIMEOUT_MS",
    "LATEST_VERSION",
    "WRITE_LOCK",
    "Database",
    "InvalidIdentifierError",
    "current_version",
    "migrate",
    "new_id",
    "validate_id",
]


def open_database(path, *, busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS) -> Database:
    """Open and migrate a database in one call (the Slice 3a entry point)."""
    database = Database(path, busy_timeout_ms=busy_timeout_ms)
    migrate(database)
    return database


__all__.append("open_database")
