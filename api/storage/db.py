"""SQLite connection factory and process-wide write serialization.

Design: ADR "SQLite concurrency".

WHY A LOCK AND NOT JUST WAL — read before touching this module
--------------------------------------------------------------
FastAPI executes sync (`def`) endpoints in a THREADPOOL, so several threads of
the SAME process can reach the storage layer concurrently. WAL mode only lets
readers run alongside a writer; it does NOT make two concurrent writers safe —
they still contend and surface as `SQLITE_BUSY` ("database is locked"), and any
read-then-write sequence can lose an update. The layer therefore combines:

1. **WAL** journal mode — concurrent readers, no reader/writer blocking.
2. **`busy_timeout`** (default 5000 ms) — defense in depth if any unguarded
   contention ever slips through (e.g. an external process).
3. **A process-wide `threading.Lock`** (:data:`WRITE_LOCK`) held for the whole
   duration of every write transaction. This is what actually serializes writes.

HARD OPERATIONAL CONSTRAINT: the `api` service MUST run as a SINGLE worker
process (`--workers 1`). :data:`WRITE_LOCK` is process-scoped, so a second
worker process would hold its own lock and silently defeat the serialization.
Slice 3a encodes that constraint as a config-guard test. PostgreSQL is the
documented upgrade path if multi-process scaling is ever required.

Connections are THREAD-LOCAL: an `sqlite3.Connection` is not safely shared
across threads, and reusing one per thread avoids reopening the file per query.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Union

#: Milliseconds SQLite waits on a locked database before raising `SQLITE_BUSY`.
DEFAULT_BUSY_TIMEOUT_MS = 5000

#: THE process-wide write lock. Module-level on purpose: it must be shared by
#: every :class:`Database` instance in the process, not per-instance.
WRITE_LOCK = threading.Lock()


def connect(
    path: Union[str, Path],
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
) -> sqlite3.Connection:
    """Open a configured connection: WAL, busy_timeout, row mappings."""
    timeout_ms = int(busy_timeout_ms)
    connection = sqlite3.connect(
        str(path),
        # Python's own guard would raise before SQLite ever sees the call; we
        # manage thread affinity ourselves (one connection per thread) and
        # serialize writes with WRITE_LOCK.
        check_same_thread=False,
        timeout=timeout_ms / 1000.0,
        isolation_level="DEFERRED",
    )
    connection.row_factory = sqlite3.Row
    # PRAGMA does not accept `?` placeholders. Both values below are literals
    # or ints coerced with int(), never caller-supplied strings.
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute(f"PRAGMA busy_timeout={timeout_ms}")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


class Database:
    """Thread-local connections over one SQLite file, with serialized writes."""

    def __init__(
        self,
        path: Union[str, Path],
        busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    ) -> None:
        self.path = str(path)
        self.busy_timeout_ms = int(busy_timeout_ms)
        self._local = threading.local()
        self._all_connections: list[sqlite3.Connection] = []
        self._registry_lock = threading.Lock()

    # -- connections -------------------------------------------------------

    def connection(self) -> sqlite3.Connection:
        """The calling thread's connection, opened on first use."""
        connection = getattr(self._local, "connection", None)
        if connection is None:
            connection = connect(self.path, self.busy_timeout_ms)
            self._local.connection = connection
            with self._registry_lock:
                self._all_connections.append(connection)
        return connection

    def close_all(self) -> None:
        """Close every connection this Database opened (tests / shutdown)."""
        with self._registry_lock:
            connections, self._all_connections = self._all_connections, []
        for connection in connections:
            try:
                connection.close()
            except sqlite3.Error:  # pragma: no cover - best effort teardown
                pass
        self._local = threading.local()

    # -- transactions ------------------------------------------------------

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """Serialized write transaction: commits on success, rolls back on error.

        The process-wide lock is held for the WHOLE transaction, not just the
        statement, so a multi-statement write is atomic with respect to other
        threads as well as to SQLite.
        """
        with WRITE_LOCK:
            connection = self.connection()
            try:
                with connection:  # commit on success, rollback on exception
                    yield connection
            finally:
                # `with connection` does not end an implicitly opened read
                # transaction; make sure nothing stays pending under the lock.
                if connection.in_transaction:  # pragma: no cover - safety net
                    connection.rollback()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Read-only access. Deliberately does NOT take the write lock (WAL)."""
        yield self.connection()


__all__ = ["DEFAULT_BUSY_TIMEOUT_MS", "WRITE_LOCK", "Database", "connect"]
