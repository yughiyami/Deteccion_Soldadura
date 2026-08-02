"""CIELAB conversion, specular masking and illumination normalization.

Design reference: `Module A Pipeline` steps 2, 3 and 5.

Two hard design constraints are encoded here:

* Illumination normalization is a **global L-channel shift only**. CLAHE was
  explicitly rejected in the ADR because it alters LOCAL contrast and corrupts
  the chromatic signal that ΔE2000 detection relies on. Do not add it.
* a/b are never normalized. The system assumes constant illuminant
  chromaticity between pattern and production captures (see
  `Assumptions & Limits`).
"""

from __future__ import annotations

import cv2
import numpy as np

#: Specular L threshold as stated in the design, on the 8-bit (0-255) scale.
SPECULAR_L_MIN_8BIT = 245.0
#: Same criterion expressed in CIE units (L in [0, 100]) used by :func:`to_lab`.
SPECULAR_L_MIN = SPECULAR_L_MIN_8BIT * 100.0 / 255.0
#: "Low chroma" bound for sqrt(a^2 + b^2) in CIE units. The design states the
#: criterion qualitatively ("local chroma is low") without a number; 10.0 is the
#: smallest reasonable call: it accepts near-neutral blowout while rejecting
#: bright but strongly chromatic pixels (which are signal, not glare).
SPECULAR_CHROMA_MAX = 10.0


def to_lab(bgr: np.ndarray) -> np.ndarray:
    """Convert an 8-bit BGR image to CIELAB in true CIE units.

    Returns a ``float32`` array with ``L`` in ``[0, 100]`` and ``a``/``b``
    roughly in ``[-128, 127]``. OpenCV's 8-bit Lab output is quantised and
    offset (L scaled by 255/100, a/b offset by +128), which is unusable as a
    direct input to ΔE2000, so the conversion goes through the float path.
    """
    array = np.asarray(bgr)
    if array.dtype == np.uint8:
        array = array.astype(np.float32) / 255.0
    else:
        array = array.astype(np.float32)
    return cv2.cvtColor(array, cv2.COLOR_BGR2Lab).astype(np.float32)


def chroma(lab: np.ndarray) -> np.ndarray:
    """Per-pixel chroma ``sqrt(a^2 + b^2)`` in CIE units."""
    lab = np.asarray(lab, dtype=np.float32)
    return np.sqrt(lab[..., 1] ** 2 + lab[..., 2] ** 2)


def specular_mask(
    lab: np.ndarray,
    l_min: float = SPECULAR_L_MIN,
    chroma_max: float = SPECULAR_CHROMA_MAX,
) -> np.ndarray:
    """Boolean mask of specular-highlight pixels (saturated L AND low chroma).

    Specular pixels are excluded from every statistic and from the area
    denominators (see `Module A Pipeline` step 3).
    """
    lab = np.asarray(lab, dtype=np.float32)
    return (lab[..., 0] >= l_min) & (chroma(lab) <= chroma_max)


def illumination_normalize(
    lab: np.ndarray,
    pattern_mean_l: float,
    valid_mask: np.ndarray,
) -> np.ndarray:
    """Shift the capture's L channel so its valid-pixel mean matches the pattern.

    ``L' = L + (mean_L_pattern - mean_L_capture)`` computed over non-specular
    (valid) pixels only. ``a``/``b`` are returned untouched. If there are no
    valid pixels the input is returned unchanged.
    """
    lab = np.asarray(lab, dtype=np.float32)
    valid_mask = np.asarray(valid_mask, dtype=bool)
    if not valid_mask.any():
        return lab.copy()

    shift = float(pattern_mean_l) - float(lab[..., 0][valid_mask].mean())
    out = lab.copy()
    out[..., 0] = out[..., 0] + shift
    return out
