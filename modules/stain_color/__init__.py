"""Deterministic colour filter for surface stains: RUST, OIL or INCONCLUSIVE.

Public API::

    from modules.stain_color import analyze
    result = analyze(image_bgr, (x1, y1, x2, y2), exclude_boxes=other_boxes)

Pure functions of their inputs (no I/O, no FastAPI). Verdicts: ``OXIDO``,
``ACEITE`` (pattern ``iridiscente`` or ``oscuro``) and ``NO CONCLUYENTE``.

Facts that drive the design
---------------------------
* The surface model is trained on GC10-DET, which is greyscale (published, and
  measured locally: 285/285 sampled images have zero inter-channel spread) and
  has NO rust class. Served classes: Punching, Weld_line, Crescent_gap,
  Water_spot, Oil_spot, Silk_spot, Inclusion, Rolled_pit, Crease, Waist_folding
  (read from the model metadata into ``Detection.class_name``). The detector
  never learned colour, so this filter is the only chromatic evidence, and a
  greyscale photo returns NO CONCLUYENTE, never a guess.
* Magnetite (black rust) is dark and near neutral, so colour alone cannot
  separate it from oil. Every dark verdict carries that caveat, and the API
  reports agreement with an Oil_spot as CONSISTENTE, never as a confirmation.
  ``Inclusion`` is not annotated: inclusions are dark by nature.
* The colour gate is LOCAL (box + steel ring, on a smoothed crop): colour
  elsewhere in the frame and independent channel noise are not evidence.
* Thresholds are PROVISIONAL: the repo has no real colour photos of rust or oil
  to calibrate on. ``config.py`` tags each constant as sourced or estimate.

Precedence
----------
Iridescence is tested before rust (see ``analysis.analyze``): a rainbow film
may contain enough red/yellow pixels to pass the rust fraction, but rust never
spans three hue sectors with circular hue variance above 0.5.
"""

from __future__ import annotations

from .analysis import analyze, clip_box, image_color_spread
from .config import DEFAULT_CONFIG, StainColorConfig
from .result import (
    PATTERN_DARK,
    PATTERN_IRIDESCENT,
    StainColorMetrics,
    StainColorResult,
    Verdict,
)

__all__ = [
    "analyze",
    "clip_box",
    "image_color_spread",
    "DEFAULT_CONFIG",
    "StainColorConfig",
    "StainColorMetrics",
    "StainColorResult",
    "Verdict",
    "PATTERN_DARK",
    "PATTERN_IRIDESCENT",
]
