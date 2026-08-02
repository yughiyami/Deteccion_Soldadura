"""Connection factory invariants: WAL, busy_timeout, process-wide write lock.

Design: ADR "SQLite concurrency" — WAL alone is NOT sufficient, because FastAPI
runs sync endpoints in a THREADPOOL and several threads of the same process can
write concurrently. The storage layer therefore combines WAL + ``busy_timeout``
+ a single process-wide ``threading.Lock`` around every write.
"""

from __future__ import annotations

import sqlite3
import threading

import pytest

from api.storage import db as db_module

pytestmark = pytest.mark.integration


def test_connection_enables_wal_journal_mode(db):
    mode = db.connection().execute("PRAGMA journal_mode").fetchone()[0]

    assert mode.lower() == "wal"


def test_connection_sets_a_non_zero_busy_timeout(db):
    timeout = db.connection().execute("PRAGMA busy_timeout").fetchone()[0]

    assert timeout == db_module.DEFAULT_BUSY_TIMEOUT_MS
    assert timeout >= 1000


def test_busy_timeout_is_configurable(db_path):
    database = db_module.Database(db_path, busy_timeout_ms=1234)
    try:
        assert database.connection().execute("PRAGMA busy_timeout").fetchone()[0] == 1234
    finally:
        database.close_all()


def test_rows_are_returned_as_mappings(db):
    row = db.connection().execute("SELECT 1 AS answer").fetchone()

    assert row["answer"] == 1


def test_write_holds_the_process_wide_lock_while_open(db):
    assert not db_module.WRITE_LOCK.locked()

    with db.write():
        assert db_module.WRITE_LOCK.locked()

    assert not db_module.WRITE_LOCK.locked()


def test_the_write_lock_is_shared_by_every_database_instance(tmp_path):
    """Process-wide means process-wide: two Database objects, one lock."""
    first = db_module.Database(tmp_path / "a.db")
    second = db_module.Database(tmp_path / "b.db")
    entered = threading.Event()
    blocked = threading.Event()

    def writer():
        with second.write():
            blocked.set()

    try:
        with first.write():
            thread = threading.Thread(target=writer, daemon=True)
            thread.start()
            entered.set()
            assert not blocked.wait(timeout=0.2), "second writer was not serialized"
        thread.join(timeout=5)
        assert blocked.is_set()
    finally:
        first.close_all()
        second.close_all()


def test_write_commits_on_success(db):
    with db.write() as conn:
        conn.execute("CREATE TABLE t (v INTEGER)")
        conn.execute("INSERT INTO t (v) VALUES (?)", (1,))

    assert db.connection().execute("SELECT count(*) FROM t").fetchone()[0] == 1


def test_write_rolls_back_and_releases_the_lock_on_error(db):
    with db.write() as conn:
        conn.execute("CREATE TABLE t (v INTEGER)")

    with pytest.raises(RuntimeError):
        with db.write() as conn:
            conn.execute("INSERT INTO t (v) VALUES (?)", (1,))
            raise RuntimeError("boom")

    assert db.connection().execute("SELECT count(*) FROM t").fetchone()[0] == 0
    assert not db_module.WRITE_LOCK.locked()


def test_each_thread_gets_its_own_connection(db):
    """sqlite3 connections are not safely shareable across threads."""
    main_conn = db.connection()
    seen: list[sqlite3.Connection] = []

    thread = threading.Thread(target=lambda: seen.append(db.connection()))
    thread.start()
    thread.join()

    assert seen and seen[0] is not main_conn


def test_reads_do_not_take_the_write_lock(db):
    db.connection().execute("SELECT 1").fetchone()

    assert not db_module.WRITE_LOCK.locked()
