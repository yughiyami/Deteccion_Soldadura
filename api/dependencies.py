"""FastAPI dependency providers.

Three seams, deliberately small:

``get_settings``          every filesystem path (tests override this one).
``get_database``          a migrated, process-shared :class:`Database` per path.
``get_inference_service`` the YOLO backend — ONNX Runtime by default since
                          Slice 3b, `.pt` where `INFERENCE_BACKEND` says so.

The database is cached per resolved path because :class:`api.storage.db.Database`
owns the process-wide write lock; opening a second instance for the same file
would create a second lock and defeat write serialization (ADR "SQLite
concurrency").
"""

from __future__ import annotations

import threading
from typing import Dict, Optional

from fastapi import Depends

from .services.inference_service import InferenceService, build_inference_service
from .settings import Settings, settings_from_env
from .storage import Database, open_database

_DATABASES: Dict[str, Database] = {}
_DATABASES_LOCK = threading.Lock()

_INFERENCE_SERVICE: Optional[InferenceService] = None
_INFERENCE_LOCK = threading.Lock()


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
    """The process-wide inference router, built once from the environment.

    Cached for the same reason the database is: the router owns the ONNX
    sessions, and one shared `InferenceSession` per model is the whole point of
    the "ONNX session concurrency" ADR. Rebuilding it per request would reload
    the graph every time.
    """
    global _INFERENCE_SERVICE
    with _INFERENCE_LOCK:
        if _INFERENCE_SERVICE is None:
            _INFERENCE_SERVICE = build_inference_service()
        return _INFERENCE_SERVICE


def reset_inference_service() -> None:
    """Forget the cached router (test helper; also drops the ONNX sessions)."""
    global _INFERENCE_SERVICE
    with _INFERENCE_LOCK:
        _INFERENCE_SERVICE = None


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
    "reset_inference_service",
]
