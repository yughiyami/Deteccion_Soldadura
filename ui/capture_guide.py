"""Module B's capture-time ROI: the FIXED CAPTURE GUIDE variant.

Spec: `vgroove-metrology` — "the required capture-time bounding box
(operator-drawn or a fixed UI capture guide the joint must be placed within)".
Design: "Module B Pipeline", step 4.

WHY THE FIXED GUIDE AND NOT A DRAWABLE CANVAS
---------------------------------------------
Both variants are spec-legal. This slice ships the guide, for four reasons that
are about the operator, not about the code:

1. **A drawn box is a new, unpinned front-end dependency.**
   `streamlit-drawable-canvas` is a bundled JS component with its own Streamlit
   version compatibility window; it would be the only such dependency in an
   otherwise pure-Python ui image, and it would need re-verification on every
   Streamlit bump. The whole point of this slice is that the ui container is
   thin.
2. **A drawn box needs display->original coordinate rescaling.** Streamlit
   renders the canvas at a fixed display width, so a box drawn at 700 px must be
   scaled back to the capture's native resolution before it is sent. That
   rescaling is a silent-error surface: a wrong factor does not crash, it just
   crops the wrong region and Module B answers "bevel vertex not visible" — a
   NO MEDIBLE the operator cannot diagnose.
3. **A fixed guide makes captures COMPARABLE.** The same frame, capture after
   capture, means the same ROI fraction and the same Otsu histogram support. A
   freehand box makes every capture a slightly different measurement setup.
4. **It matches how the rest of this design works.** The ArUco marker is already
   a physical, operator-placed reference; "align the joint inside the frame" is
   the same shop-floor gesture, and it can be done while looking at the part
   rather than at a mouse.

The operator still gets one control: the guide's size as a fraction of the
frame, so a wide plate and a narrow coupon both fit. The default is a 60% x 50%
centred window.

The functions here are pure so that the box the UI sends is testable without
Streamlit and without a browser.
"""

from __future__ import annotations

from typing import Tuple

Rect = Tuple[int, int, int, int]

#: A 60% x 50% centred window: wide enough for the two bevel faces and the root
#: band, tight enough to keep fixtures, background and the ArUco marker out of
#: the ROI-scoped Otsu histogram.
DEFAULT_WIDTH_FRACTION = 0.60
DEFAULT_HEIGHT_FRACTION = 0.50

#: `/vgroove` declares `bbox_w`/`bbox_h` with `gt=0`; a rounded-down zero would
#: be a 422 instead of a measurement.
MIN_SIDE_PX = 1


def guide_bbox(
    image_width: int,
    image_height: int,
    *,
    width_fraction: float = DEFAULT_WIDTH_FRACTION,
    height_fraction: float = DEFAULT_HEIGHT_FRACTION,
) -> Rect:
    """The centred capture-guide rectangle as ``(x, y, w, h)`` in image pixels."""
    if image_width <= 0 or image_height <= 0:
        raise ValueError("image dimensions must be positive")
    for name, fraction in (
        ("width_fraction", width_fraction),
        ("height_fraction", height_fraction),
    ):
        if not 0.0 < fraction <= 1.0:
            raise ValueError(f"{name} must be in (0, 1]; got {fraction}")

    width = max(MIN_SIDE_PX, min(image_width, int(round(image_width * width_fraction))))
    height = max(
        MIN_SIDE_PX, min(image_height, int(round(image_height * height_fraction)))
    )
    x = (image_width - width) // 2
    y = (image_height - height) // 2
    return x, y, width, height


def format_rect(rect: Rect) -> str:
    """`"x,y,w,h"` — the string form `/patterns` accepts for roi/critical_zone."""
    return ",".join(str(int(value)) for value in rect)


__all__ = [
    "DEFAULT_HEIGHT_FRACTION",
    "DEFAULT_WIDTH_FRACTION",
    "MIN_SIDE_PX",
    "Rect",
    "format_rect",
    "guide_bbox",
]
