"""FastAPI dependency providers.

Three seams, deliberately small:

``get_settings``          every filesystem path (tests override this one).
``get_database``          a migrated, process-shared :class:`Database` per path.
``get_inference_service`` the YOLO backend — a placeholder in Slice 3a, swapped
                          for the ONNX implementation in Slice 3b WITHOUT
                          touching any route signature.

The database is cached per resolved path because :class:`api.storage.db.Database`
owns the process-wide write lock; opening a second instance for the same file
would create a second lock and defeat write serialization (ADR "SQLite
concurrency").
"""

from __future__ import annotations

import threading
from typing import Dict

from fastapi import Depends

from .services.inference_service import InferenceService, PlaceholderInferenceService
from .settings import Settings, settings_from_env
from .storage import Database, open_database

_DATABASES: Dict[str, Database] = {}
_DATABASES_LOCK = threading.Lock()


def get_settings() -> Settings:
    return settings_from_env()


def get_database(settings: Settings = Depends(get_settings)) -> Database:
    settings.ensure_directories()
    key = str(settings.db_path.resolve())
    with _DATABASES_LOCK:
        database = _DATABASES.get(key)
        if database is None:
            database = open_database(settings.db_path)
            _DATABASES[key] = database
    return database


def get_inference_service() -> InferenceService:
    """Slice 3b replaces this provider; the routes stay exactly as they are."""
    return PlaceholderInferenceService()


def reset_database_cache() -> None:
    """Close and forget every cached connection (test/teardown helper)."""
    with _DATABASES_LOCK:
        for database in _DATABASES.values():
            database.close_all()
        _DATABASES.clear()


__all__ = [
    "get_database",
    "get_inference_service",
    "get_settings",
    "reset_database_cache",
]
