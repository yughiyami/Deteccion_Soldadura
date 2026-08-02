"""AWS D1.1 acceptance rules and the minimum-valid-area gate.

Spec: Requirements "Global Contaminated-Area Rule (AWS D1.1)" and
"Critical Sub-Zone Rule Near Bevel".
Design: `Module A Pipeline` steps 4 and 9.

Both rules are evaluated INDEPENDENTLY and both may fire for the same capture;
:func:`evaluate` therefore returns the full list of fired rules, never just the
first match.
"""

from __future__ import annotations

from typing import List, Optional

#: Deviant area over total valid inspected surface, in percent.
GLOBAL_AREA_THRESHOLD_PCT = 2.0
#: Deviant area over the critical sub-zone near the bevel, in percent.
CRITICAL_AREA_THRESHOLD_PCT = 0.5
#: Minimum fraction of the ROI that must survive specular exclusion.
MIN_VALID_AREA_RATIO = 0.50

_GLOBAL_RULE_TEMPLATE = "global area rule (AWS D1.1, threshold={threshold}%)"
_CRITICAL_RULE_TEMPLATE = "critical sub-zone rule (threshold={threshold}%)"


def _format_threshold(value: float) -> str:
    text = f"{float(value):.4f}".rstrip("0").rstrip(".")
    return text if "." in text else f"{text}.0"


def global_rule_name(threshold_pct: float = GLOBAL_AREA_THRESHOLD_PCT) -> str:
    return _GLOBAL_RULE_TEMPLATE.format(threshold=_format_threshold(threshold_pct))


def critical_rule_name(threshold_pct: float = CRITICAL_AREA_THRESHOLD_PCT) -> str:
    return _CRITICAL_RULE_TEMPLATE.format(threshold=_format_threshold(threshold_pct))


def has_sufficient_valid_area(
    valid_area: int,
    roi_area: int,
    min_ratio: float = MIN_VALID_AREA_RATIO,
) -> bool:
    """Design step 4: ``valid_area >= min_ratio * ROI_area``.

    Guards the global rule against dividing by a near-zero valid area.
    """
    if roi_area <= 0:
        return False
    return float(valid_area) >= float(min_ratio) * float(roi_area)


def area_pct(deviant_area: int, valid_area: int) -> Optional[float]:
    """Deviant-area percentage, or ``None`` when there is nothing to divide by."""
    if valid_area <= 0:
        return None
    return 100.0 * float(deviant_area) / float(valid_area)


def evaluate(
    global_area_pct: Optional[float],
    critical_area_pct: Optional[float],
    global_threshold_pct: float = GLOBAL_AREA_THRESHOLD_PCT,
    critical_threshold_pct: float = CRITICAL_AREA_THRESHOLD_PCT,
) -> List[str]:
    """Return every fired rule, in evaluation order (global, then critical).

    A ``None`` percentage means the corresponding zone is undefined or has no
    valid area, so that rule cannot fire.
    """
    fired: List[str] = []
    if global_area_pct is not None and global_area_pct >= global_threshold_pct:
        fired.append(global_rule_name(global_threshold_pct))
    if critical_area_pct is not None and critical_area_pct >= critical_threshold_pct:
        fired.append(critical_rule_name(critical_threshold_pct))
    return fired
