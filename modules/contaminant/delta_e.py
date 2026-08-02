"""CIEDE2000 colour difference and the scalar deviance rule.

Design reference: ADR "ΔE formulation" and `Module A Pipeline` steps 6-7.

Implementation note (dependency choice): `requirements.txt` pins no
colour-science library, and the CIEDE2000 formula is a closed-form expression
that vectorises cleanly in NumPy. Rather than add a new runtime dependency to a
container image that already has a fragile OpenCV resolution story (see the
design's "Dependencies: OpenCV package conflict" section), ΔE2000 is
implemented directly here and pinned to the Sharma et al. (2005) conformance
test data in `tests/unit/test_contaminant_delta_e.py`.

**Do not** replace this scalar rule with per-channel Lab band thresholds.
ΔE2000 already combines ΔL'/ΔC'/ΔH' into one perceptual scalar; thresholding it
against three independent per-channel bands is mathematically incoherent.
"""

from __future__ import annotations

import numpy as np

#: sigma multiplier. 2.5 * sigma_delta_e ~ 98.8% one-sided coverage of clean
#: pattern variation (ADR "Contaminant k").
DEFAULT_K = 2.5

_POW25_7 = 25.0**7


def delta_e_2000(
    lab1: np.ndarray,
    lab2: np.ndarray,
    k_l: float = 1.0,
    k_c: float = 1.0,
    k_h: float = 1.0,
) -> np.ndarray:
    """Vectorised CIEDE2000 difference between two CIELAB arrays.

    Both inputs must have a trailing axis of size 3 (``L``, ``a``, ``b`` in CIE
    units) and are broadcast against each other, so an ``(H, W, 3)`` image can
    be compared against a single ``(3,)`` reference colour. Returns an array
    shaped like the broadcast result without the trailing colour axis.
    """
    lab1 = np.asarray(lab1, dtype=np.float64)
    lab2 = np.asarray(lab2, dtype=np.float64)

    l1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    l2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]

    c1 = np.hypot(a1, b1)
    c2 = np.hypot(a2, b2)
    c_bar = 0.5 * (c1 + c2)
    c_bar7 = c_bar**7
    g = 0.5 * (1.0 - np.sqrt(c_bar7 / (c_bar7 + _POW25_7)))

    a1p = (1.0 + g) * a1
    a2p = (1.0 + g) * a2
    c1p = np.hypot(a1p, b1)
    c2p = np.hypot(a2p, b2)

    h1p = np.degrees(np.arctan2(b1, a1p)) % 360.0
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360.0
    # atan2(0, 0) is defined as 0 by the standard; numpy already returns 0.
    h1p = np.where((np.abs(a1p) + np.abs(b1)) == 0.0, 0.0, h1p)
    h2p = np.where((np.abs(a2p) + np.abs(b2)) == 0.0, 0.0, h2p)

    delta_lp = l2 - l1
    delta_cp = c2p - c1p

    c_prod = c1p * c2p
    dhp = h2p - h1p
    dhp = np.where(dhp > 180.0, dhp - 360.0, dhp)
    dhp = np.where(dhp < -180.0, dhp + 360.0, dhp)
    dhp = np.where(c_prod == 0.0, 0.0, dhp)
    delta_hp = 2.0 * np.sqrt(c_prod) * np.sin(np.radians(0.5 * dhp))

    l_bar_p = 0.5 * (l1 + l2)
    c_bar_p = 0.5 * (c1p + c2p)

    h_sum = h1p + h2p
    h_abs_diff = np.abs(h1p - h2p)
    h_bar_p = np.where(
        c_prod == 0.0,
        h_sum,
        np.where(
            h_abs_diff <= 180.0,
            0.5 * h_sum,
            np.where(h_sum < 360.0, 0.5 * (h_sum + 360.0), 0.5 * (h_sum - 360.0)),
        ),
    )

    t = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar_p - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar_p))
        + 0.32 * np.cos(np.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar_p - 63.0))
    )

    delta_theta = 30.0 * np.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    c_bar_p7 = c_bar_p**7
    r_c = 2.0 * np.sqrt(c_bar_p7 / (c_bar_p7 + _POW25_7))
    r_t = -np.sin(np.radians(2.0 * delta_theta)) * r_c

    l_offset = (l_bar_p - 50.0) ** 2
    s_l = 1.0 + (0.015 * l_offset) / np.sqrt(20.0 + l_offset)
    s_c = 1.0 + 0.045 * c_bar_p
    s_h = 1.0 + 0.015 * c_bar_p * t

    term_l = delta_lp / (k_l * s_l)
    term_c = delta_cp / (k_c * s_c)
    term_h = delta_hp / (k_h * s_h)

    return np.sqrt(
        term_l**2 + term_c**2 + term_h**2 + r_t * term_c * term_h
    )


def deviant_mask(
    lab: np.ndarray,
    pattern_mean_lab: np.ndarray,
    sigma_delta_e: float,
    k: float = DEFAULT_K,
) -> np.ndarray:
    """Boolean mask of deviant pixels.

    ``deviant = ΔE2000(pixel_lab, pattern_mean_lab) >= k * sigma_delta_e``.

    ``sigma_delta_e`` is the capture-time-fixed value persisted with the golden
    pattern. It is NEVER recomputed from the production capture.
    """
    distances = delta_e_2000(lab, np.asarray(pattern_mean_lab, dtype=np.float64))
    return distances >= (float(k) * float(sigma_delta_e))
