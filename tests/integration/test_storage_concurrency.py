"""Concurrent-write stress test for the storage layer (task 2.9).

Design: ADR "SQLite concurrency". FastAPI runs sync endpoints in a THREADPOOL,
so several threads of the SAME process write concurrently. WAL alone does not
prevent `SQLITE_BUSY` or lost updates — the storage layer adds a process-wide
`threading.Lock` plus `busy_timeout`, and increments the recapture counter with
one atomic SQL statement.

These tests assert both halves of that contract:

* no `sqlite3.OperationalError` ("database is locked" / `SQLITE_BUSY`), and
* no lost updates — the final counter equals the number of increments performed.
"""

from __future__ import annotations

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from api.storage import measurements as measurements_store
from api.storage import recovery
from api.storage.ids import new_id
from modules.vgroove.result import no_medible as vgroove_no_medible

pytestmark = pytest.mark.integration

#: Deliberately more threads than the counter is "supposed" to see at once.
THREADS = 8
ITERATIONS_PER_THREAD = 25
TOTAL_INCREMENTS = THREADS * ITERATIONS_PER_THREAD


def _run(worker, threads=THREADS):
    """Run ``worker(index)`` on ``threads`` threads released simultaneously."""
    start = threading.Barrier(threads)
    errors: list[BaseException] = []

    def wrapped(index):
        start.wait(timeout=10)
        try:
            worker(index)
        except BaseException as exc:  # noqa: BLE001 - re-raised after join
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=threads) as pool:
        list(pool.map(wrapped, range(threads)))
    return errors


def test_concurrent_attempt_increments_never_lose_an_update(db):
    """8 threads x 25 increments on ONE measurement_id => exactly 200 attempts."""
    measurement = measurements_store.record_measurement(
        db, joint_id=new_id(), result=vgroove_no_medible("image blurry")
    )

    def worker(index):
        for _ in range(ITERATIONS_PER_THREAD):
            recovery.record_failed_attempt(db, measurement.id, f"cause from t{index}")

    errors = _run(worker)

    assert not [e for e in errors if isinstance(e, sqlite3.OperationalError)], (
        "SQLITE_BUSY / database-is-locked leaked through the write lock"
    )
    assert errors == []
    assert recovery.get_state(db, measurement.id).attempts == TOTAL_INCREMENTS


def test_the_counter_row_is_created_exactly_once_under_contention(db):
    """The UPSERT must not race itself into duplicate/failed first inserts."""
    measurement = measurements_store.record_measurement(
        db, joint_id=new_id(), result=vgroove_no_medible("image blurry")
    )

    errors = _run(lambda _: recovery.record_failed_attempt(db, measurement.id, "x"))

    assert errors == []
    rows = db.connection().execute(
        "SELECT count(*) AS n FROM recapture_attempts WHERE measurement_id = ?",
        (measurement.id,),
    ).fetchone()
    assert rows["n"] == 1
    assert recovery.get_state(db, measurement.id).attempts == THREADS


def test_concurrent_measurement_inserts_all_land(db):
    joint_id = new_id()

    def worker(_):
        for _ in range(ITERATIONS_PER_THREAD):
            measurements_store.record_measurement(
                db, joint_id=joint_id, result=vgroove_no_medible("image blurry")
            )

    errors = _run(worker)

    assert errors == []
    assert len(measurements_store.list_measurements(db, joint_id)) == TOTAL_INCREMENTS


def test_concurrent_increments_across_distinct_measurements_are_isolated(db):
    ids = [
        measurements_store.record_measurement(
            db, joint_id=new_id(), result=vgroove_no_medible("image blurry")
        ).id
        for _ in range(THREADS)
    ]

    def worker(index):
        for _ in range(ITERATIONS_PER_THREAD):
            recovery.record_failed_attempt(db, ids[index], "image blurry")

    errors = _run(worker)

    assert errors == []
    for measurement_id in ids:
        assert recovery.get_state(db, measurement_id).attempts == ITERATIONS_PER_THREAD


def test_multi_statement_read_modify_write_is_atomic_across_threads(db):
    """This is what the process-wide lock buys that atomic SQL alone does not.

    The counter increments use atomic SQL, so they would survive even without
    the lock. A multi-statement transaction that READS a row and then WRITES a
    value derived from it cannot: two threads would interleave their SELECTs and
    lose an update (or collide on the write upgrade and raise `SQLITE_BUSY`).
    `Database.write()` holds the lock for the WHOLE transaction, so it is safe.
    """
    with db.write() as conn:
        conn.execute("CREATE TABLE counter (id INTEGER PRIMARY KEY, n INTEGER)")
        conn.execute("INSERT INTO counter (id, n) VALUES (1, 0)")

    def worker(_):
        for _ in range(ITERATIONS_PER_THREAD):
            with db.write() as conn:
                current = conn.execute("SELECT n FROM counter WHERE id = 1").fetchone()
                conn.execute(
                    "UPDATE counter SET n = ? WHERE id = 1", (current["n"] + 1,)
                )

    errors = _run(worker)

    assert errors == []
    assert db.connection().execute("SELECT n FROM counter").fetchone()[0] == (
        TOTAL_INCREMENTS
    )


def test_reads_are_not_blocked_while_a_write_transaction_is_open(db):
    """WAL: readers must not be serialized behind the writer."""
    measurement = measurements_store.record_measurement(
        db, joint_id=new_id(), result=vgroove_no_medible("image blurry")
    )
    read_done = threading.Event()

    def reader():
        recovery.get_state(db, measurement.id)
        read_done.set()

    with db.write() as conn:
        conn.execute(
            "UPDATE recapture_attempts SET attempts = attempts + 1 "
            "WHERE measurement_id = ?",
            (measurement.id,),
        )
        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        assert read_done.wait(timeout=5), "reader was blocked by the writer"

    thread.join(timeout=5)
