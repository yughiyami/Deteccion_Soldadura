"""Migration mechanism: `schema_version` + ordered, idempotent SQL steps.

Design: ADR "Migrations" (zero-dependency, no Alembic) and the SQLite Schema
section.
"""

from __future__ import annotations

import pytest

from api.storage import db as db_module
from api.storage import migrations

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "schema_version",
    "patterns",
    "fichas",
    "measurements",
    "recapture_attempts",
}


def _tables(database):
    rows = database.connection().execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    )
    return {row["name"] for row in rows}


def _columns(database, table):
    # PRAGMA does not accept placeholders; `table` is a hard-coded literal here.
    rows = database.connection().execute(f"PRAGMA table_info({table})")
    return [row["name"] for row in rows]


def test_fresh_database_reports_version_zero(db_path):
    database = db_module.Database(db_path)
    try:
        assert migrations.current_version(database) == 0
    finally:
        database.close_all()


def test_migrate_creates_every_table(db):
    assert EXPECTED_TABLES <= _tables(db)


def test_migrate_records_the_latest_version(db):
    assert migrations.current_version(db) == migrations.LATEST_VERSION
    assert migrations.LATEST_VERSION == len(migrations.MIGRATIONS)


def test_migrate_is_idempotent(db):
    applied = migrations.migrate(db)

    assert applied == []
    assert migrations.current_version(db) == migrations.LATEST_VERSION


def test_migrate_returns_the_steps_it_applied(db_path):
    database = db_module.Database(db_path)
    try:
        applied = migrations.migrate(database)
        assert [step.version for step in applied] == [
            step.version for step in migrations.MIGRATIONS
        ]
    finally:
        database.close_all()


def test_migration_versions_are_unique_and_strictly_ordered():
    versions = [step.version for step in migrations.MIGRATIONS]

    assert versions == sorted(versions)
    assert len(set(versions)) == len(versions)
    assert versions[0] == 1


def test_patterns_table_matches_the_designed_columns(db):
    assert _columns(db, "patterns") == [
        "id",
        "material",
        "lote",
        "capture_date",
        "signature_json",
        "recal_policy",
        "recal_date",
    ]


def test_fichas_table_matches_the_designed_columns(db):
    assert _columns(db, "fichas") == [
        "joint_id",
        "created_at",
        "pdf_path",
        "payload_json",
    ]


def test_measurements_table_matches_the_designed_columns(db):
    assert _columns(db, "measurements") == [
        "id",
        "joint_id",
        "kind",
        "provenance",
        "value_json",
        "verdict",
        "fired_rules",
        "cause",
        "created_at",
    ]


def test_recapture_attempts_table_matches_the_designed_columns(db):
    assert _columns(db, "recapture_attempts") == [
        "measurement_id",
        "attempts",
        "last_cause",
        "unlocked_manual",
        "updated_at",
    ]


def test_measurements_cause_is_nullable(db):
    """`cause` holds the NO MEDIBLE diagnosis and is NULL otherwise."""
    info = {
        row["name"]: row
        for row in db.connection().execute("PRAGMA table_info(measurements)")
    }

    assert info["cause"]["notnull"] == 0
    assert info["verdict"]["notnull"] == 1
