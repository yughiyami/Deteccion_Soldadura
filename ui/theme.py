"""Design tokens for the NDT console: the ONE source of colour.

`.streamlit/config.toml` is generated from :func:`streamlit_theme` (a test fails
if the file drifts) and every component takes its colours from here.

Approach (high-performance HMI): muted neutral surfaces, one restrained
technical accent (steel blue), and saturated green / amber / red RESERVED for
process state. State is never colour alone: every status also carries a text
label and an icon. Text pairs reach WCAG 4.5:1, graphical pairs 3:1
(`tests/unit/test_ui_theme.py`).
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

# -- surfaces -----------------------------------------------------------------
BG = "#12161A"
SURFACE = "#1A1F24"
RAISED = "#222930"
SIDEBAR_BG = "#0F1316"
BORDER = "#66737F"  # widget outlines: 3:1 against the surfaces
HAIRLINE = "#323B44"  # decorative card edges and dividers
TRACK = "#2C353E"

# -- text ---------------------------------------------------------------------
TEXT = "#E6EBF0"
TEXT_MUTED = "#9FACB9"

# -- accent (information, selection, focus; never process state) -------------
ACCENT = "#5DB4DC"  # accent TEXT and marks on dark surfaces
ON_ACCENT = "#0B0F12"
ACCENT_FILL = "#2A78A0"  # Streamlit primaryColor: buttons, checkboxes, sliders (white label)
ON_FILL = "#FFFFFF"
BAND = "#3F7D99"  # acceptance band in gauges: neutral-technical, not a status

# -- process state (reserved) -------------------------------------------------
OK = "#5CC08F"
WARN = "#E8B04A"
FAIL = "#F47F77"
OK_BG = "#17332A"
WARN_BG = "#372C14"
FAIL_BG = "#3D1F1E"

STATE_COLORS: Dict[str, Tuple[str, str]] = {
    # state -> (foreground, tinted background)
    "ok": (OK, OK_BG),
    "warn": (WARN, WARN_BG),
    "fail": (FAIL, FAIL_BG),
    "neutral": (TEXT_MUTED, RAISED),
}

FONT_MONO = 'ui-monospace, "Cascadia Mono", "SF Mono", Consolas, monospace'

#: (name, foreground, background): text, must reach 4.5:1.
TEXT_PAIRS = (
    ("text on app background", TEXT, BG),
    ("text on surface", TEXT, SURFACE),
    ("text on raised surface", TEXT, RAISED),
    ("text on sidebar", TEXT, SIDEBAR_BG),
    ("muted text on app background", TEXT_MUTED, BG),
    ("muted text on surface", TEXT_MUTED, SURFACE),
    ("muted text on raised surface", TEXT_MUTED, RAISED),
    ("muted text on sidebar", TEXT_MUTED, SIDEBAR_BG),
    ("accent text on app background", ACCENT, BG),
    ("accent text on raised surface", ACCENT, RAISED),
    ("label on accent chip", ON_ACCENT, ACCENT),
    ("white label on primary fill", ON_FILL, ACCENT_FILL),
    ("ok text on app background", OK, BG),
    ("ok text on raised surface", OK, RAISED),
    ("warn text on app background", WARN, BG),
    ("warn text on raised surface", WARN, RAISED),
    ("fail text on app background", FAIL, BG),
    ("fail text on raised surface", FAIL, RAISED),
    ("ok text on ok tint", OK, OK_BG),
    ("warn text on warn tint", WARN, WARN_BG),
    ("fail text on fail tint", FAIL, FAIL_BG),
    ("text on ok tint", TEXT, OK_BG),
    ("text on warn tint", TEXT, WARN_BG),
    ("text on fail tint", TEXT, FAIL_BG),
)

#: (name, foreground, background): non-text marks, must reach 3:1.
GRAPHIC_PAIRS = (
    ("widget border on surface", BORDER, SURFACE),
    ("widget border on app background", BORDER, BG),
    ("accent mark on raised surface", ACCENT, RAISED),
    ("primary fill on app background", ACCENT_FILL, BG),
    ("primary fill on raised surface", ACCENT_FILL, RAISED),
    ("acceptance band on raised surface", BAND, RAISED),
    ("ok mark on raised surface", OK, RAISED),
    ("warn mark on raised surface", WARN, RAISED),
    ("fail mark on raised surface", FAIL, RAISED),
    ("marker (text colour) on gauge track", TEXT, TRACK),
)


def _channel(value: int) -> float:
    srgb = value / 255
    return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4


def relative_luminance(colour: str) -> float:
    colour = colour.lstrip("#")
    red, green, blue = (int(colour[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG 2.x contrast ratio, symmetric in its arguments."""
    first, second = relative_luminance(foreground), relative_luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def streamlit_theme() -> Dict[str, Any]:
    """The `[theme]` table of `.streamlit/config.toml`."""
    return {
        "theme": {
            "base": "dark",
            "primaryColor": ACCENT_FILL,
            "backgroundColor": BG,
            "secondaryBackgroundColor": SURFACE,
            "textColor": TEXT,
            "linkColor": ACCENT,
            "borderColor": BORDER,
            "dataframeBorderColor": BORDER,
            "dataframeHeaderBackgroundColor": RAISED,
            "redColor": FAIL,
            "orangeColor": WARN,
            "yellowColor": WARN,
            "greenColor": OK,
            "blueColor": ACCENT,
            "font": "sans-serif",
            "headingFontSizes": ["1.9rem", "1.45rem", "1.2rem", "1.05rem", "0.95rem", "0.9rem"],
            "headingFontWeights": [600, 600, 600, 600, 600, 600],
            "showWidgetBorder": True,
            "baseRadius": "4px",
            "buttonRadius": "4px",
            "showSidebarBorder": True,
            "sidebar": {
                "backgroundColor": SIDEBAR_BG,
                "secondaryBackgroundColor": SURFACE,
            },
        }
    }


def global_css() -> str:
    """Component styles shared by gauges, cards, chips and the step indicator."""
    return f"""
<style>
  .block-container {{ padding-top: 2.2rem; max-width: 1280px; }}
  h1, h2, h3, h4 {{ letter-spacing: 0; color: {TEXT}; }}
  .ndt-muted {{ color: {TEXT_MUTED}; }}
  .ndt-num {{ font-variant-numeric: tabular-nums; }}

  /* step indicator */
  .ndt-steps {{ display: flex; flex-wrap: wrap; gap: .4rem; margin: .25rem 0 1.4rem; }}
  .ndt-step {{ flex: 1 1 170px; padding: .55rem .8rem; border-top: 3px solid {HAIRLINE}; background: {BG};
    color: {TEXT_MUTED}; font-size: .9rem; line-height: 1.25; }}
  .ndt-step b {{ display: block; font-weight: 600; color: {TEXT_MUTED}; }}
  .ndt-step small {{ color: {TEXT_MUTED}; }}
  .ndt-step[aria-current="step"] {{ border-top-color: {ACCENT}; background: {SURFACE}; }}
  .ndt-step[aria-current="step"] b {{ color: {TEXT}; }}
  .ndt-step.done {{ border-top-color: {OK}; }}
  .ndt-step.done b {{ color: {TEXT}; }}

  /* panels and cards */
  .ndt-card {{ background: {RAISED}; border: 1px solid {HAIRLINE}; border-radius: 6px;
    padding: .9rem 1rem; margin: .25rem 0 .75rem; }}
  .ndt-card h4 {{ margin: 0 0 .35rem; font-size: 1rem; }}
  .ndt-kv {{ display: flex; justify-content: space-between; gap: 1rem;
    padding: .28rem 0; border-bottom: 1px solid {TRACK}; font-size: .92rem; }}
  .ndt-kv:last-child {{ border-bottom: 0; }}
  .ndt-kv span:first-child {{ color: {TEXT_MUTED}; }}
  .ndt-kv span:last-child {{ text-align: right; font-variant-numeric: tabular-nums; }}

  /* status chips: icon + text, colour is secondary */
  .ndt-chip {{ display: inline-flex; align-items: center; gap: .4rem; padding: .18rem .6rem;
    border-radius: 3px; font-weight: 600; font-size: .85rem; border: 1px solid currentColor; }}
  .ndt-chip.ok {{ color: {OK}; background: {OK_BG}; }}
  .ndt-chip.warn {{ color: {WARN}; background: {WARN_BG}; }}
  .ndt-chip.fail {{ color: {FAIL}; background: {FAIL_BG}; }}
  .ndt-chip.neutral {{ color: {TEXT_MUTED}; background: {RAISED}; }}
  .ndt-banner {{ display: flex; gap: .7rem; align-items: flex-start; padding: .8rem 1rem;
    border-radius: 6px; border: 1px solid currentColor; margin: .5rem 0 .9rem; }}
  .ndt-banner.ok {{ color: {OK}; background: {OK_BG}; }}
  .ndt-banner.warn {{ color: {WARN}; background: {WARN_BG}; }}
  .ndt-banner.fail {{ color: {FAIL}; background: {FAIL_BG}; border-width: 2px; }}
  .ndt-banner.neutral {{ color: {TEXT_MUTED}; background: {RAISED}; }}
  .ndt-banner .body {{ color: {TEXT}; }}
  .ndt-banner .body strong {{ color: inherit; }}

  /* KPI tiles */
  .ndt-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: .6rem; margin: .4rem 0 .8rem; }}
  .ndt-kpi {{ background: {RAISED}; border: 1px solid {HAIRLINE}; border-radius: 6px; padding: .6rem .8rem; }}
  .ndt-kpi .k {{ color: {TEXT_MUTED}; font-size: .8rem; }}
  .ndt-kpi .v {{ font-size: 1.5rem; font-weight: 600; font-variant-numeric: tabular-nums;
    font-family: {FONT_MONO}; color: {TEXT}; }}

  /* gauges */
  .ndt-gauges {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: .8rem; align-items: start; }}
  .ndt-gauge {{ background: {RAISED}; border: 1px solid {HAIRLINE}; border-radius: 6px;
    padding: .7rem .9rem .8rem; text-align: center; }}
  .ndt-gauge-label {{ color: {TEXT_MUTED}; font-size: .85rem; text-align: left; }}
  .ndt-gauge > svg {{ width: 100%; height: auto; max-width: 320px; display: block; margin: .2rem auto 0; }}
  .ndt-readout {{ font-family: {FONT_MONO}; font-variant-numeric: tabular-nums; color: {TEXT};
    font-size: 1.9rem; font-weight: 600; line-height: 1.1; }}
  .ndt-readout .u {{ font-size: 1rem; color: {TEXT_MUTED}; margin-left: .2rem; font-weight: 500; }}
  .ndt-state {{ display: inline-flex; align-items: center; gap: .35rem; margin-top: .35rem;
    font-weight: 600; font-size: .88rem; }}
  .ndt-state.ok {{ color: {OK}; }} .ndt-state.warn {{ color: {WARN}; }}
  .ndt-state.fail {{ color: {FAIL}; }} .ndt-state.neutral {{ color: {TEXT_MUTED}; }}
  .ndt-limits {{ color: {TEXT_MUTED}; font-size: .82rem; margin-top: .15rem; }}

  /* status table of the sidebar */
  .ndt-sys {{ font-size: .86rem; }}
  .ndt-sys .row {{ display: flex; justify-content: space-between; align-items: center; gap: .6rem; padding: .22rem 0; }}

  /* parameter tables and advice lists */
  .ndt-table {{ width: 100%; border-collapse: collapse; font-size: .92rem; }}
  .ndt-table th {{ text-align: left; color: {TEXT_MUTED}; font-weight: 500; font-size: .8rem;
    padding: .3rem .6rem; border-bottom: 1px solid {HAIRLINE}; }}
  .ndt-table td {{ padding: .42rem .6rem; border-bottom: 1px solid {TRACK}; vertical-align: top; }}
  .ndt-table td.v {{ font-variant-numeric: tabular-nums; font-weight: 600; }}
  .ndt-table small {{ display: block; color: {TEXT_MUTED}; font-weight: 400; }}
  .ndt-missing {{ color: {TEXT_MUTED}; font-style: italic; font-weight: 400; }}
  .ndt-conf {{ white-space: nowrap; color: {TEXT_MUTED}; font-size: .85rem; }}
  .ndt-advice {{ display: flex; gap: .7rem; align-items: flex-start; padding: .5rem 0;
    border-bottom: 1px solid {TRACK}; font-size: .92rem; }}
  .ndt-advice .ndt-chip {{ flex: none; min-width: 7.6rem; justify-content: flex-start; }}
  .ndt-advice .meta {{ color: {TEXT_MUTED}; font-size: .8rem; }}
  .ndt-title-row {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: .6rem 1rem; }}
  .ndt-title-row .big {{ font-size: 1.5rem; font-weight: 600; font-family: {FONT_MONO}; }}

  /* disclaimers stay visible and quiet */
  .ndt-disclaimer {{ border-left: 3px solid {WARN}; background: {SURFACE}; padding: .6rem .9rem;
    margin: .5rem 0; font-size: .9rem; color: {TEXT}; }}
  .ndt-source a {{ color: {ACCENT}; }}
  [data-testid="stSidebar"] .stButton button {{ justify-content: flex-start; }}
</style>
"""


__all__ = [
    "ACCENT",
    "ACCENT_FILL",
    "BAND",
    "BG",
    "BORDER",
    "FAIL",
    "FONT_MONO",
    "GRAPHIC_PAIRS",
    "HAIRLINE",
    "OK",
    "ON_ACCENT",
    "ON_FILL",
    "RAISED",
    "SIDEBAR_BG",
    "STATE_COLORS",
    "SURFACE",
    "TEXT",
    "TEXT_MUTED",
    "TEXT_PAIRS",
    "TRACK",
    "WARN",
    "contrast_ratio",
    "global_css",
    "relative_luminance",
    "streamlit_theme",
]
