"""HTML building blocks. Every dynamic value is escaped HERE, once.

Components never concatenate raw strings into markup: they call these helpers,
which run `html.escape(..., quote=True)` on text and attribute values. A status
is always an icon plus a text label (never colour alone).
"""

from __future__ import annotations

import html
from typing import Iterable, Optional, Sequence, Tuple

from ui import theme

TONES = ("ok", "warn", "fail", "neutral")


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _tone(tone: str) -> str:
    return tone if tone in TONES else "neutral"


def icon(tone: str, size: int = 16) -> str:
    """Status glyph drawn with shapes, so it renders without any icon font."""
    tone = _tone(tone)
    colour = theme.STATE_COLORS[tone][0]
    paths = {
        "ok": '<circle cx="8" cy="8" r="6.5"/><path d="M4.8 8.3l2.2 2.2 4.2-4.6"/>',
        "warn": '<path d="M8 2l6.5 11.5h-13z"/><path d="M8 6.5v3.2M8 11.4v.2"/>',
        "fail": '<circle cx="8" cy="8" r="6.5"/><path d="M5.4 5.4l5.2 5.2M10.6 5.4l-5.2 5.2"/>',
        "neutral": '<circle cx="8" cy="8" r="6.5"/><path d="M5 8h6"/>',
    }[tone]
    return (
        f'<svg class="ndt-state-icon" width="{size}" height="{size}" viewBox="0 0 16 16" '
        f'aria-hidden="true" focusable="false" fill="none" stroke="{colour}" '
        f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>'
    )


def chip(tone: str, text: str) -> str:
    tone = _tone(tone)
    return f'<span class="ndt-chip {tone}">{icon(tone, 14)}{esc(text)}</span>'


def banner(tone: str, title: str, body: Optional[str] = None) -> str:
    tone = _tone(tone)
    detail = f"<div>{esc(body)}</div>" if body else ""
    return (
        f'<div class="ndt-banner {tone}" role="status">{icon(tone, 20)}'
        f'<div class="body"><strong>{esc(title)}</strong>{detail}</div></div>'
    )


def key_values(rows: Iterable[Tuple[str, str]]) -> str:
    body = "".join(
        f'<div class="ndt-kv"><span>{esc(key)}</span><span>{esc(value)}</span></div>'
        for key, value in rows
    )
    return f'<div class="ndt-card">{body}</div>'


def kpis(items: Sequence[Tuple[str, str]]) -> str:
    tiles = "".join(
        f'<div class="ndt-kpi"><div class="k">{esc(label)}</div>'
        f'<div class="v">{esc(value)}</div></div>'
        for label, value in items
    )
    return f'<div class="ndt-kpis">{tiles}</div>'


__all__ = ["TONES", "banner", "chip", "esc", "icon", "key_values", "kpis"]
