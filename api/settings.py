"""Runtime paths for the API process.

One frozen dataclass owns every filesystem location the service touches, so a
test overrides a SINGLE dependency (`api.dependencies.get_settings`) to redirect
the database and every asset directory into `tmp_path`.

Layout under ``data_dir``::

    inspection.db        SQLite (WAL) — see api.storage
    patterns/<id>.png    golden-pattern reference frame (see below)
    patterns/<id>.json   its roi / critical_zone sidecar
    artifacts/<joint_id>/*.png   annotated images (Slice 3b/4b)

Why the reference frame lives on disk: the `patterns` table persists the
capture-time SIGNATURE only, but Module A's alignment gate needs the reference
IMAGE to compute the ArUco homography for every production capture. Storing the
image (plus the ROI rectangles, which are also not columns) as a sidecar asset
keeps the Slice 2 schema untouched.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

#: Overrides the data root; used by docker-compose to point at a mounted volume.
DATA_DIR_ENV = "INSPECTION_DATA_DIR"

DEFAULT_DATA_DIR = Path("data")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = DEFAULT_DATA_DIR

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "inspection.db"

    @property
    def pattern_assets_dir(self) -> Path:
        return Path(self.data_dir) / "patterns"

    @property
    def artifacts_dir(self) -> Path:
        return Path(self.data_dir) / "artifacts"

    def ensure_directories(self) -> "Settings":
        for directory in (self.data_dir, self.pattern_assets_dir, self.artifacts_dir):
            Path(directory).mkdir(parents=True, exist_ok=True)
        return self


def settings_from_env() -> Settings:
    return Settings(data_dir=Path(os.environ.get(DATA_DIR_ENV, DEFAULT_DATA_DIR)))


__all__ = ["DATA_DIR_ENV", "DEFAULT_DATA_DIR", "Settings", "settings_from_env"]
