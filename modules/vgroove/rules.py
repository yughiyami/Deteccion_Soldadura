"""AWS D1.1 acceptance ranges for the Single-V included angle and root gap.

Spec: Requirements "Acceptance Range — Included Angle (AWS D1.1)" and
"Acceptance Range — Root Gap (AWS D1.1)".
Design: `Module B Pipeline` step 12.

Both ranges are INCLUSIVE and both rules are evaluated independently, so a joint
that is out of tolerance on angle and gap reports both. Firing a rule means
RECHAZADO — a real measurement outside tolerance — and never NO MEDIBLE.
"""

from __future__ import annotations

from typing import List

#: Included angle acceptance range, degrees, inclusive.
ANGLE_MIN_DEG = 55.0
ANGLE_MAX_DEG = 65.0
#: Root gap acceptance range, millimetres, inclusive.
GAP_MIN_MM = 2.0
GAP_MAX_MM = 3.0

_ANGLE_RULE_TEMPLATE = "included angle out of AWS D1.1 range ({low}-{high}°)"
_GAP_RULE_TEMPLATE = "root gap out of AWS D1.1 range ({low}-{high}mm)"


def _trim(value: float) -> str:
    text = f"{float(value):.4f}".rstrip("0").rstrip(".")
    return text or "0"


def _decimal(value: float) -> str:
    text = _trim(value)
    return text if "." in text else f"{text}.0"


def angle_rule_name(
    low: float = ANGLE_MIN_DEG, high: float = ANGLE_MAX_DEG
) -> str:
    return _ANGLE_RULE_TEMPLATE.format(low=_trim(low), high=_trim(high))


def gap_rule_name(low: float = GAP_MIN_MM, high: float = GAP_MAX_MM) -> str:
    return _GAP_RULE_TEMPLATE.format(low=_decimal(low), high=_decimal(high))


def evaluate(
    angle_deg: float,
    root_gap_mm: float,
    angle_min_deg: float = ANGLE_MIN_DEG,
    angle_max_deg: float = ANGLE_MAX_DEG,
    gap_min_mm: float = GAP_MIN_MM,
    gap_max_mm: float = GAP_MAX_MM,
) -> List[str]:
    """Return every fired rule, in evaluation order (angle, then gap)."""
    fired: List[str] = []
    if not (angle_min_deg <= float(angle_deg) <= angle_max_deg):
        fired.append(angle_rule_name(angle_min_deg, angle_max_deg))
    if not (gap_min_mm <= float(root_gap_mm) <= gap_max_mm):
        fired.append(gap_rule_name(gap_min_mm, gap_max_mm))
    return fired
