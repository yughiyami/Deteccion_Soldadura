"""Shared fixtures for the storage/API integration suite.

Every test gets a private, file-backed SQLite database in ``tmp_path``: WAL mode
is a no-op on ``:memory:`` databases, and the concurrency tests need real
cross-thread connections, so an on-disk file is mandatory here.
"""

from __future__ import annotations

import pytest

from api.storage import db as db_module
from api.storage import migrations


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "inspection.db"


@pytest.fixture
def db(db_path):
    """A migrated :class:`api.storage.db.Database` on a temp file."""
    database = db_module.Database(db_path)
    migrations.migrate(database)
    try:
        yield database
    finally:
        database.close_all()
