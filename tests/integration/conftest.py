"""Shared fixtures for the storage/API integration suite.

Every test gets a private, file-backed SQLite database in ``tmp_path``: WAL mode
is a no-op on ``:memory:`` databases, and the concurrency tests need real
cross-thread connections, so an on-disk file is mandatory here.
"""

from __future__ import annotations

import cv2
import numpy as np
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


# --- Slice 3a: FastAPI TestClient wiring ---------------------------------


@pytest.fixture
def settings(tmp_path):
    """Per-test :class:`api.settings.Settings` rooted in ``tmp_path``.

    Overriding this single dependency redirects BOTH the SQLite file and the
    pattern/artifact asset directories, so no test ever touches the real
    ``data/`` tree.
    """
    from api.settings import Settings

    return Settings(data_dir=tmp_path / "data").ensure_directories()


@pytest.fixture
def api_app(settings):
    """The real application with only its settings dependency overridden."""
    from api.dependencies import get_settings, reset_database_cache
    from api.main import create_app

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        yield app
    finally:
        app.dependency_overrides.clear()
        # The provider caches one Database per path so the process-wide write
        # lock is shared; drop it so a temp directory can be cleaned up.
        reset_database_cache()


@pytest.fixture
def client(api_app):
    from fastapi.testclient import TestClient

    with TestClient(api_app) as test_client:
        yield test_client


@pytest.fixture
def api_db(settings):
    """The same database the API writes to, for direct assertions."""
    from api.storage import open_database

    database = open_database(settings.db_path)
    try:
        yield database
    finally:
        database.close_all()


def encode_png(image: np.ndarray) -> bytes:
    """Encode a BGR array as PNG bytes for a multipart upload."""
    ok, buffer = cv2.imencode(".png", image)
    assert ok, "fixture image could not be PNG-encoded"
    return buffer.tobytes()


def upload(image: np.ndarray, name: str = "capture.png"):
    """A `files=` mapping for an image upload."""
    return {"file": (name, encode_png(image), "image/png")}
