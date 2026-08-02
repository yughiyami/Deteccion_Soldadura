"""Shared pytest configuration for the whole test tree.

Adds the repository root to ``sys.path`` so tests can import first-party
packages (``modules``, ``api``) without an editable install, and exposes the
fixtures package directory as an importable namespace.

This scaffold is cross-cutting: unit (Modules A/B), integration (FastAPI +
SQLite) and parity (ONNX vs .pt) suites all rely on it.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
