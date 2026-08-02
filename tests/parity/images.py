"""The FIXED 30-image parity set (task 3b.6).

Design: "Testing Strategy" — parity runs on a fixed 30-image set.

WHY THESE IMAGES
----------------
The repository ships no dedicated 30-image evaluation dataset, and the training
corpora (GC10-DET / NEU-DET for surface, Kaggle Welding Defect for weld) are not
committed — only `docs/images/{surface,welding}_batch/*.jpg`, the 12 mosaic
sheets Ultralytics saved during the original training runs. Those ARE real
photographs from each model's own training/validation distribution, which is
exactly what a parity set needs: inputs the network responds to strongly enough
that the two backends have something to disagree about. Synthetic noise would
produce zero detections on both sides and a test that passes vacuously — hence
`test_the_parity_set_is_not_vacuous`.

Twelve sheets is not thirty images, so each sheet also contributes deterministic
crops. The enumeration below is crop-MAJOR (every sheet at full size first, then
every sheet's top-left quadrant, then top-right until the count is reached), so
all twelve sheets appear at least twice and the set covers two different input
resolutions — 1920 px and 960 px sources letterbox to 640 with different scale
factors, which is precisely where a pre-processing mismatch would hide.

The manifest is a pure function of the checked-in files: no RNG, no sampling, no
ordering dependence on the filesystem. Slice 5 re-runs this identical set against
the retrained weights (task 5.7), so it must not move.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

import cv2
import numpy as np

from api.services.model_catalog import MODELS, SURFACE, WELD

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Model name -> the batch sheet directory that model was trained on.
SOURCE_DIRS: Dict[str, Path] = {
    SURFACE: REPO_ROOT / "docs" / "images" / "surface_batch",
    WELD: REPO_ROOT / "docs" / "images" / "welding_batch",
}

PARITY_SET_SIZE = 30

#: Crop order. "full" first so every sheet is used whole before any is halved.
CROPS: Tuple[str, ...] = ("full", "tl", "tr", "bl", "br")


class ParityImage(NamedTuple):
    identifier: str
    path: Path
    crop: str

    def load(self) -> np.ndarray:
        image = cv2.imread(str(self.path), cv2.IMREAD_COLOR)
        if image is None:  # pragma: no cover - a deleted fixture, not a mismatch
            raise FileNotFoundError(f"parity image unreadable: {self.path}")
        return _crop(image, self.crop)


def _crop(image: np.ndarray, crop: str) -> np.ndarray:
    if crop == "full":
        return image
    height, width = image.shape[:2]
    half_h, half_w = height // 2, width // 2
    rows = slice(0, half_h) if crop in ("tl", "tr") else slice(half_h, height)
    cols = slice(0, half_w) if crop in ("tl", "bl") else slice(half_w, width)
    return np.ascontiguousarray(image[rows, cols])


def parity_set(model: str, size: int = PARITY_SET_SIZE) -> List[ParityImage]:
    """The deterministic ``size``-image parity set for ``model``."""
    if model not in MODELS:
        raise LookupError(model)
    sources = sorted(SOURCE_DIRS[model].glob("*.jpg"))
    if not sources:
        raise FileNotFoundError(f"no parity source sheets in {SOURCE_DIRS[model]}")

    images: List[ParityImage] = []
    for crop in CROPS:
        for path in sources:
            if len(images) == size:
                return images
            images.append(ParityImage(f"{path.stem}:{crop}", path, crop))
    raise ValueError(
        f"only {len(images)} parity images available for '{model}', needed {size}"
    )


__all__ = ["PARITY_SET_SIZE", "ParityImage", "SOURCE_DIRS", "parity_set"]
