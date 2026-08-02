"""Golden-pattern chromatic signature.

Spec: Requirement "Statistical Golden Pattern Signature".
Design: `Module A Pipeline` step 6, ADR "ΔE formulation", SQLite Schema
(`patterns.signature_json`).

CRITICAL INVARIANT — read before touching this module:

``sigma_delta_e`` is computed **ONCE**, at golden-pattern capture or
recalibration time, from the golden pattern's OWN reference-region pixels: it
is the standard deviation of those pixels' ΔE2000 distances from their own
``pattern_mean_lab``. It is persisted with the pattern record and reused
UNMODIFIED for every subsequent production inspection. It is NEVER recomputed
from a production capture — a production image contains no golden-pattern
pixels, so a live recomputation measures contamination variance, not pattern
variance, and silently inflates the acceptance threshold exactly when the part
is dirtiest.

:class:`PatternSignature` is frozen for that reason.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Tuple

import numpy as np

from .delta_e import delta_e_2000

Triplet = Tuple[float, float, float]


@dataclass(frozen=True)
class PatternSignature:
    """Capture-time signature persisted in `patterns.signature_json`."""

    #: Mean CIELAB colour of the reference region — the ΔE2000 reference.
    pattern_mean_lab: Triplet
    #: Per-channel (L, a, b) means, retained for diagnostics/future use.
    channel_means: Triplet
    #: Per-channel (L, a, b) standard deviations, diagnostics only. These are
    #: NOT the acceptance threshold; the accept/reject rule is scalar ΔE2000.
    channel_stds: Triplet
    #: Standard deviation of the pattern's own pixels' ΔE2000 distances from
    #: ``pattern_mean_lab``. Capture-time fixed; never recomputed live.
    sigma_delta_e: float

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form for `patterns.signature_json`."""
        return {
            "pattern_mean_lab": list(self.pattern_mean_lab),
            "channel_means": list(self.channel_means),
            "channel_stds": list(self.channel_stds),
            "sigma_delta_e": self.sigma_delta_e,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PatternSignature":
        return cls(
            pattern_mean_lab=tuple(float(v) for v in payload["pattern_mean_lab"]),
            channel_means=tuple(float(v) for v in payload["channel_means"]),
            channel_stds=tuple(float(v) for v in payload["channel_stds"]),
            sigma_delta_e=float(payload["sigma_delta_e"]),
        )


def compute_signature(pattern_pixels: np.ndarray) -> PatternSignature:
    """Compute the capture-time signature from golden-pattern CIELAB pixels.

    ``pattern_pixels`` may be ``(H, W, 3)`` or ``(N, 3)`` CIELAB values (CIE
    units, as produced by :func:`modules.contaminant.color.to_lab`). Call this
    exactly once per pattern capture/recalibration and persist the result.
    """
    pixels = np.asarray(pattern_pixels, dtype=np.float64).reshape(-1, 3)
    if pixels.size == 0:
        raise ValueError("cannot compute a pattern signature from zero pixels")

    means = pixels.mean(axis=0)
    stds = pixels.std(axis=0)
    distances = delta_e_2000(pixels, means)

    return PatternSignature(
        pattern_mean_lab=tuple(float(v) for v in means),
        channel_means=tuple(float(v) for v in means),
        channel_stds=tuple(float(v) for v in stds),
        sigma_delta_e=float(distances.std()),
    )


__all__ = ["PatternSignature", "compute_signature"]
