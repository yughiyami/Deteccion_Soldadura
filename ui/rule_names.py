"""Spanish display names for the acceptance rules the modules report.

The modules name their rules in English and those strings are stored with the
measurement and printed in the PDF, so they are never changed. The operator
console translates them for display only, keeping the numbers they carry
(thresholds and ranges). Unknown rules come back verbatim: a new module rule
must reach the operator without a UI change.

Pure: no Streamlit, no I/O, no import from ``modules`` (the UI is a thin client).
"""

from __future__ import annotations

import re
from typing import Any, Iterable, List, Optional

_NUM = r"(?P<{}>\d+(?:\.\d+)?)"

#: (pattern over the module's rule name, Spanish template). Anchored: a rule that
#: only partly matches is left verbatim rather than half-translated.
_RULES = (
    (
        re.compile(rf"^global area rule \(AWS D1\.1, threshold={_NUM.format('t')}%\)$"),
        "Regla de área global (AWS D1.1, umbral {t} %)",
    ),
    (
        re.compile(rf"^critical sub-zone rule \(threshold={_NUM.format('t')}%\)$"),
        "Regla de la subzona crítica (umbral {t} %)",
    ),
    (
        re.compile(
            rf"^included angle out of AWS D1\.1 range \({_NUM.format('low')}-{_NUM.format('high')}°\)$"
        ),
        "Ángulo incluido fuera del rango AWS D1.1 ({low}-{high}°)",
    ),
    (
        re.compile(
            rf"^root gap out of AWS D1\.1 range \({_NUM.format('low')}-{_NUM.format('high')}\s*mm\)$"
        ),
        "Separación de raíz fuera del rango AWS D1.1 ({low}-{high} mm)",
    ),
)


def display(rule: Any) -> str:
    """The rule as shown to the operator; verbatim when it is not a known one."""
    if rule is None:
        return ""
    text = rule if isinstance(rule, str) else str(rule)
    stripped = text.strip()
    for pattern, template in _RULES:
        match = pattern.match(stripped)
        if match:
            return template.format(**match.groupdict())
    return text


def display_all(rules: Optional[Iterable[Any]]) -> List[str]:
    return [display(rule) for rule in rules or ()]


__all__ = ["display", "display_all"]
