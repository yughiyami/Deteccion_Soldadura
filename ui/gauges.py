"""Readouts for the bevel angle, root gap and contaminated area (inline SVG).

Pure functions that return HTML strings; no Streamlit, no extra dependency.
Design rules:

* The acceptance band comes from the API (`GET /acceptance-criteria`), never
  from a constant here. Without limits the value is still shown, with no band,
  and the readout says the limits are unavailable.
* Out-of-scale values clamp the MARKER to the end of the scale but the real
  number is always printed. `None` / NaN / inf render "Sin valor" and no marker.
* State is icon + text; the marker colour is a secondary cue. Each gauge is a
  `role="img"` with an `aria-label` carrying value, unit, limits and state.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Tuple

from ui import theme
from ui.markup import esc, icon

Scale = Tuple[float, float]

STATE_TEXT = {
    "ok": "Dentro de tolerancia",
    "below": "Bajo el límite inferior",
    "above": "Sobre el límite superior",
    "no_value": "Sin valor",
    "no_limits": "Límites no disponibles",
}
_TONE = {"ok": "ok", "below": "fail", "above": "fail", "no_value": "neutral", "no_limits": "neutral"}


@dataclass(frozen=True)
class Limit:
    """An acceptance range; a ``None`` bound is open on that side."""

    minimum: Optional[float]
    maximum: Optional[float]
    unit: str
    upper_inclusive: bool = True

    @classmethod
    def from_payload(cls, payload: Any) -> Optional["Limit"]:
        if not isinstance(payload, Mapping):
            return None
        low, high = _number(payload.get("minimum")), _number(payload.get("maximum"))
        if low is None and high is None:
            return None
        return cls(low, high, str(payload.get("unit") or ""), bool(payload.get("upper_inclusive", True)))


@dataclass(frozen=True)
class GaugeState:
    key: str

    @property
    def text(self) -> str:
        return STATE_TEXT[self.key]

    @property
    def tone(self) -> str:
        return _TONE[self.key]


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def evaluate(value: Any, limit: Optional[Limit]) -> GaugeState:
    number = _number(value)
    if number is None:
        return GaugeState("no_value")
    if limit is None:
        return GaugeState("no_limits")
    if limit.minimum is not None and number < limit.minimum:
        return GaugeState("below")
    if limit.maximum is not None:
        over = number > limit.maximum if limit.upper_inclusive else number >= limit.maximum
        if over:
            return GaugeState("above")
    return GaugeState("ok")


def auto_scale(limit: Limit) -> Scale:
    """Scale that frames the acceptance band with room on both sides."""
    low, high = limit.minimum, limit.maximum
    if low is not None and high is not None:
        margin = 2 * (high - low)
        return max(0.0, low - margin) if low >= 0 else low - margin, high + margin
    if high is not None:
        return 0.0, 3 * high
    return 0.0, max(3 * (low or 0.0), 1.0)


def position(value: float, scale: Scale) -> float:
    low, high = scale
    return min(1.0, max(0.0, (value - low) / (high - low)))


# -- text formatting -------------------------------------------------------------


def fmt(value: float, decimals: int = 1) -> str:
    return f"{value:.{decimals}f}"


def fmt_limit(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def with_unit(text: str, unit: str) -> str:
    if not unit:
        return text
    return f"{text}{unit}" if unit == "°" else f"{text} {unit}"


def limits_text(limit: Optional[Limit]) -> str:
    if limit is None:
        return "Límites no disponibles"
    low, high = limit.minimum, limit.maximum
    if low is not None and high is not None:
        return f"Aceptación: {fmt_limit(low)} – {with_unit(fmt_limit(high), limit.unit)}"
    if high is not None:
        sign = "≤" if limit.upper_inclusive else "<"
        return f"Aceptación: {sign} {with_unit(fmt_limit(high), limit.unit)}"
    return f"Aceptación: ≥ {with_unit(fmt_limit(low or 0.0), limit.unit)}"


# -- shared pieces ---------------------------------------------------------------


def _band_range(limit: Limit, scale: Scale) -> Tuple[float, float]:
    low = scale[0] if limit.minimum is None else limit.minimum
    high = scale[1] if limit.maximum is None else limit.maximum
    return position(low, scale), position(high, scale)


def _aria(label: str, number: Optional[float], unit: str, decimals: int, limit: Optional[Limit],
          state: GaugeState, off_scale: bool) -> str:
    reading = "sin valor" if number is None else with_unit(fmt(number, decimals), unit)
    parts = [f"{label}: {reading}", limits_text(limit), state.text if number is not None else ""]
    if off_scale:
        parts.append("fuera de escala")
    return ". ".join(part for part in parts if part)


def _readout_html(number: Optional[float], unit: str, decimals: int) -> str:
    if number is None:
        return '<div class="ndt-readout"><span aria-hidden="true">—</span></div>'
    suffix = f'<span class="u">{esc(unit)}</span>' if unit else ""
    return f'<div class="ndt-readout">{esc(fmt(number, decimals))}{suffix}</div>'


def _wrap(label: str, svg: str, number: Optional[float], unit: str, decimals: int,
          limit: Optional[Limit], state: GaugeState, off_scale: bool) -> str:
    tone = state.tone
    state_text = state.text + (" · fuera de escala" if off_scale else "")
    return (
        f'<div class="ndt-gauge" data-state="{state.key}">'
        f'<div class="ndt-gauge-label">{esc(label)}</div>{svg}'
        f"{_readout_html(number, unit, decimals)}"
        f'<div class="ndt-state {tone}">{icon(tone, 15)}<span>{esc(state_text)}</span></div>'
        f'<div class="ndt-limits">{esc(limits_text(limit))}</div></div>'
    )


def _context(value: Any, limit: Optional[Limit], scale: Optional[Scale], unit: Optional[str]):
    number = _number(value)
    state = evaluate(value, limit)
    if scale is None and limit is not None:
        scale = auto_scale(limit)
    shown_unit = unit if unit is not None else (limit.unit if limit else "")
    off = number is not None and scale is not None and not scale[0] <= number <= scale[1]
    pos = position(number, scale) if number is not None and scale is not None else None
    return number, state, scale, shown_unit, off, pos


_STATE_FILL = {"ok": theme.OK, "fail": theme.FAIL, "neutral": theme.TEXT_MUTED, "warn": theme.WARN}


# -- angular gauge ---------------------------------------------------------------

_CX, _CY, _R = 130.0, 120.0, 82.0


def _point(frac: float, radius: float) -> Tuple[float, float]:
    theta = math.pi * (1.0 - frac)
    return _CX + radius * math.cos(theta), _CY - radius * math.sin(theta)


def _arc(start: float, end: float, radius: float = _R) -> str:
    x0, y0 = _point(start, radius)
    x1, y1 = _point(end, radius)
    large = 1 if (end - start) > 0.5 else 0
    return f"M{x0:.2f} {y0:.2f} A{radius} {radius} 0 {large} 1 {x1:.2f} {y1:.2f}"


def angular_gauge(
    *,
    label: str,
    value: Any,
    limit: Optional[Limit],
    scale: Optional[Scale] = None,
    unit: Optional[str] = None,
    decimals: int = 1,
) -> str:
    number, state, scale, shown_unit, off, pos = _context(value, limit, scale, unit)
    aria = _aria(label, number, shown_unit, decimals, limit, state, off)
    parts = [
        f'<svg role="img" aria-label="{esc(aria)}" viewBox="0 0 260 150" xmlns="http://www.w3.org/2000/svg">',
        f'<path d="{_arc(0, 0.999)}" fill="none" stroke="{theme.TRACK}" stroke-width="14"/>',
    ]
    if limit is not None and scale is not None:
        start, end = _band_range(limit, scale)
        parts.append(
            f'<path class="ndt-band" d="{_arc(start, max(end, start + 0.004))}" fill="none" '
            f'stroke="{theme.BAND}" stroke-width="14"/>'
        )
        for bound in (limit.minimum, limit.maximum):
            if bound is None:
                continue
            frac = position(bound, scale)
            x0, y0 = _point(frac, _R - 11)
            x1, y1 = _point(frac, _R + 11)
            tx, ty = _point(frac, _R + 24)
            parts.append(
                f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{theme.TEXT_MUTED}" stroke-width="2"/>'
                f'<text x="{tx:.1f}" y="{ty + 4:.1f}" text-anchor="middle" font-size="14" fill="{theme.TEXT_MUTED}">'
                f"{esc(fmt_limit(bound))}</text>"
            )
    if scale is not None:
        for frac, anchor, x in ((0.0, "middle", _CX - _R), (1.0, "middle", _CX + _R)):
            end_value = scale[0] if frac == 0.0 else scale[1]
            parts.append(
                f'<text x="{x:.1f}" y="{_CY + 18:.1f}" text-anchor="{anchor}" font-size="13" '
                f'fill="{theme.TEXT_MUTED}">{esc(fmt_limit(end_value))}</text>'
            )
    if pos is not None:
        nx, ny = _point(pos, _R - 16)
        dx, dy = _point(pos, _R)
        fill = _STATE_FILL.get(state.tone, theme.TEXT)
        parts.append(
            f'<g class="ndt-marker" data-position="{pos:.3f}">'
            f'<line x1="{_CX}" y1="{_CY}" x2="{nx:.1f}" y2="{ny:.1f}" stroke="{theme.TEXT}" stroke-width="3" stroke-linecap="round"/>'
            f'<circle cx="{_CX}" cy="{_CY}" r="6" fill="{theme.TEXT}"/>'
            f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="8" fill="{fill}" stroke="{theme.RAISED}" stroke-width="2.5"/></g>'
        )
    parts.append("</svg>")
    return _wrap(label, "".join(parts), number, shown_unit, decimals, limit, state, off)


# -- linear gauge ----------------------------------------------------------------

_X0, _X1, _TY, _TH = 14.0, 286.0, 34.0, 12.0


def _x(frac: float) -> float:
    return _X0 + frac * (_X1 - _X0)


def linear_gauge(
    *,
    label: str,
    value: Any,
    limit: Optional[Limit],
    scale: Optional[Scale] = None,
    unit: Optional[str] = None,
    decimals: int = 1,
) -> str:
    number, state, scale, shown_unit, off, pos = _context(value, limit, scale, unit)
    aria = _aria(label, number, shown_unit, decimals, limit, state, off)
    parts = [
        f'<svg role="img" aria-label="{esc(aria)}" viewBox="0 0 300 78" xmlns="http://www.w3.org/2000/svg">',
        f'<rect x="{_X0}" y="{_TY}" width="{_X1 - _X0}" height="{_TH}" rx="3" fill="{theme.TRACK}"/>',
    ]
    if limit is not None and scale is not None:
        start, end = _band_range(limit, scale)
        parts.append(
            f'<rect class="ndt-band" x="{_x(start):.1f}" y="{_TY}" width="{max(_x(end) - _x(start), 2):.1f}" '
            f'height="{_TH}" fill="{theme.BAND}"/>'
        )
        for bound in (limit.minimum, limit.maximum):
            if bound is None:
                continue
            bx = _x(position(bound, scale))
            parts.append(
                f'<line x1="{bx:.1f}" y1="{_TY - 5}" x2="{bx:.1f}" y2="{_TY + _TH + 5}" stroke="{theme.TEXT_MUTED}" stroke-width="2"/>'
                f'<text x="{bx:.1f}" y="{_TY - 10}" text-anchor="middle" font-size="14" fill="{theme.TEXT_MUTED}">'
                f"{esc(fmt_limit(bound))}</text>"
            )
    if scale is not None:
        parts.append(
            f'<text x="{_X0}" y="73" text-anchor="start" font-size="13" fill="{theme.TEXT_MUTED}">{esc(fmt_limit(scale[0]))}</text>'
            f'<text x="{_X1}" y="73" text-anchor="end" font-size="13" fill="{theme.TEXT_MUTED}">{esc(fmt_limit(scale[1]))}</text>'
        )
    if pos is not None:
        mx = _x(pos)
        fill = _STATE_FILL.get(state.tone, theme.TEXT)
        parts.append(
            f'<g class="ndt-marker" data-position="{pos:.3f}">'
            f'<line x1="{mx:.1f}" y1="{_TY - 4}" x2="{mx:.1f}" y2="{_TY + _TH + 4}" stroke="{theme.TEXT}" stroke-width="3"/>'
            f'<path d="M{mx - 7:.1f} {_TY + _TH + 16} L{mx:.1f} {_TY + _TH + 5} L{mx + 7:.1f} {_TY + _TH + 16} Z" '
            f'fill="{fill}" stroke="{theme.RAISED}" stroke-width="1.5"/></g>'
        )
    parts.append("</svg>")
    return _wrap(label, "".join(parts), number, shown_unit, decimals, limit, state, off)


__all__ = [
    "GaugeState",
    "Limit",
    "STATE_TEXT",
    "angular_gauge",
    "auto_scale",
    "evaluate",
    "fmt",
    "limits_text",
    "linear_gauge",
    "position",
]
