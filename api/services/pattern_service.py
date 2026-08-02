"""Golden-pattern creation, listing, and reference-asset storage.

Spec: `inspection-api` — "Golden Pattern Management Endpoints".
Design: `Module A Pipeline` capture-time validation preamble.

WHY THERE IS AN ASSET SIDECAR
-----------------------------
The Slice 2 `patterns` table persists the capture-time SIGNATURE, which is all
the ΔE2000 rule needs. But Module A's alignment gate also needs the reference
IMAGE (it computes an ArUco homography from capture -> reference on every
production frame), and the ROI / critical-zone rectangles are likewise not
columns. Rather than reopening the Slice 2 schema, both live next to the
database as assets:

    <data_dir>/patterns/<pattern_id>.png    reference frame
    <data_dir>/patterns/<pattern_id>.json   {"roi": [...], "critical_zone": [...]}

`pattern_id` is a server-minted UUID, format-validated by
:func:`api.storage.ids.validate_id` before it is ever joined onto a path, so the
filename cannot be steered by a client (ADR "Identifier handling").

Ordering invariant, inherited from `api.storage.patterns.create_pattern`: the
ArUco gate runs FIRST. A rejected reference writes neither a row nor an asset.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from api.settings import Settings
from api.storage import Database
from api.storage import patterns as patterns_store
from api.storage.ids import validate_id
from modules.contaminant import GoldenPattern

Rect = Tuple[int, int, int, int]


class PatternAssetsMissingError(LookupError):
    """A pattern row exists but its reference image asset does not."""

    http_status = 404

    def __init__(self, pattern_id: str):
        super().__init__("golden pattern reference image is missing on disk")
        self.pattern_id = pattern_id


class PatternNotFoundError(LookupError):
    http_status = 404

    def __init__(self, pattern_id: str):
        super().__init__("no such golden pattern")
        self.pattern_id = pattern_id


def parse_rect(raw: Optional[str], field: str) -> Optional[Rect]:
    """Parse an ``"x,y,w,h"`` form field. ``None``/empty means "not given"."""
    if raw is None or not raw.strip():
        return None
    parts = [part.strip() for part in raw.split(",")]
    if len(parts) != 4:
        raise ValueError(f"{field} must be four comma-separated integers: x,y,w,h")
    try:
        values = tuple(int(part) for part in parts)
    except ValueError:
        raise ValueError(f"{field} must be four comma-separated integers: x,y,w,h")
    if values[2] <= 0 or values[3] <= 0:
        raise ValueError(f"{field} width and height must be positive")
    return values  # type: ignore[return-value]


def _image_path(settings: Settings, pattern_id: str):
    return settings.pattern_assets_dir / f"{validate_id(pattern_id, 'pattern_id')}.png"


def _sidecar_path(settings: Settings, pattern_id: str):
    return settings.pattern_assets_dir / f"{validate_id(pattern_id, 'pattern_id')}.json"


def write_assets(
    settings: Settings,
    pattern_id: str,
    *,
    reference_image: np.ndarray,
    roi: Optional[Rect],
    critical_zone: Optional[Rect],
) -> None:
    settings.ensure_directories()
    cv2.imwrite(str(_image_path(settings, pattern_id)), reference_image)
    _sidecar_path(settings, pattern_id).write_text(
        json.dumps({"roi": roi, "critical_zone": critical_zone}), encoding="utf-8"
    )


def read_assets(settings: Settings, pattern_id: str) -> Dict[str, Any]:
    path = _sidecar_path(settings, pattern_id)
    if not path.is_file():
        return {"roi": None, "critical_zone": None}
    return json.loads(path.read_text(encoding="utf-8"))


def create_pattern(
    database: Database,
    settings: Settings,
    *,
    reference_image: np.ndarray,
    material: str,
    lote: str,
    roi: Optional[Rect] = None,
    critical_zone: Optional[Rect] = None,
) -> patterns_store.PatternRecord:
    """Persist a pattern row, then its reference assets.

    Raises :class:`modules.contaminant.PatternCaptureError` (mapped to HTTP 422)
    when the reference frame has no ArUco marker; nothing is written.
    """
    record = patterns_store.create_pattern(
        database,
        reference_image=reference_image,
        material=material,
        lote=lote,
        roi=roi,
        critical_zone=critical_zone,
    )
    write_assets(
        settings,
        record.id,
        reference_image=reference_image,
        roi=roi,
        critical_zone=critical_zone,
    )
    return record


def list_patterns(
    database: Database,
    material: Optional[str] = None,
    lote: Optional[str] = None,
) -> List[patterns_store.PatternRecord]:
    return patterns_store.list_patterns(database, material=material, lote=lote)


def load_golden_pattern(
    database: Database, settings: Settings, pattern_id: str
) -> GoldenPattern:
    """Rehydrate the `GoldenPattern` Module A's `inspect` expects.

    The signature comes from SQLite (capture-time fixed, NEVER recomputed); the
    reference frame and rectangles come from the asset sidecar.
    """
    record = patterns_store.get_pattern(database, pattern_id)
    if record is None:
        raise PatternNotFoundError(pattern_id)

    image = cv2.imread(str(_image_path(settings, pattern_id)), cv2.IMREAD_COLOR)
    if image is None:
        raise PatternAssetsMissingError(pattern_id)

    assets = read_assets(settings, pattern_id)
    to_rect = lambda value: tuple(value) if value else None
    return GoldenPattern(
        reference_image=image,
        signature=record.signature,
        roi=to_rect(assets.get("roi")),
        critical_zone=to_rect(assets.get("critical_zone")),
        pattern_id=record.id,
        material=record.material,
        lote=record.lote,
    )


__all__ = [
    "PatternAssetsMissingError",
    "PatternNotFoundError",
    "create_pattern",
    "list_patterns",
    "load_golden_pattern",
    "parse_rect",
    "read_assets",
    "write_assets",
]
