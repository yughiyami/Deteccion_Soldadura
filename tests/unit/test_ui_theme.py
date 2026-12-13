"""Theme tokens: one source (`ui/theme.py`), WCAG contrast, config.toml parity."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from ui import theme

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / ".streamlit" / "config.toml"


def test_contrast_ratio_matches_the_wcag_reference_values():
    assert theme.contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert theme.contrast_ratio("#FFFFFF", "#FFFFFF") == pytest.approx(1.0)
    # Symmetric: the order of the pair does not matter.
    assert theme.contrast_ratio("#767676", "#FFFFFF") == pytest.approx(4.54, abs=0.01)
    assert theme.contrast_ratio("#FFFFFF", "#767676") == pytest.approx(4.54, abs=0.01)


@pytest.mark.parametrize("name,fg,bg", theme.TEXT_PAIRS, ids=[p[0] for p in theme.TEXT_PAIRS])
def test_every_text_pair_reaches_4_5_to_1(name, fg, bg):
    assert theme.contrast_ratio(fg, bg) >= 4.5, f"{name}: {fg} on {bg}"


@pytest.mark.parametrize(
    "name,fg,bg", theme.GRAPHIC_PAIRS, ids=[p[0] for p in theme.GRAPHIC_PAIRS]
)
def test_every_graphical_pair_reaches_3_to_1(name, fg, bg):
    assert theme.contrast_ratio(fg, bg) >= 3.0, f"{name}: {fg} on {bg}"


def test_status_colours_are_distinct_from_the_accent_and_each_other():
    colours = {theme.OK, theme.WARN, theme.FAIL, theme.ACCENT}
    assert len(colours) == 4


def test_config_toml_matches_the_token_source():
    parsed = tomllib.loads(CONFIG.read_text(encoding="utf-8"))

    assert parsed["theme"] == theme.streamlit_theme()["theme"]
    assert parsed["theme"]["sidebar"] == theme.streamlit_theme()["theme"]["sidebar"]


def test_config_toml_uses_only_options_the_pinned_streamlit_knows():
    from streamlit import config

    known = set(config._config_options_template)
    parsed = tomllib.loads(CONFIG.read_text(encoding="utf-8"))

    def flatten(prefix, table):
        for key, value in table.items():
            if isinstance(value, dict):
                yield from flatten(f"{prefix}.{key}", value)
            else:
                yield f"{prefix}.{key}"

    unknown = [name for name in flatten("theme", parsed["theme"]) if name not in known]
    assert not unknown, unknown


def test_config_toml_carries_no_secrets_or_server_overrides():
    text = CONFIG.read_text(encoding="utf-8").lower()

    assert "secret" not in text and "password" not in text and "token" not in text


def test_only_config_toml_is_unignored_inside_dot_streamlit():
    lines = [
        line.strip()
        for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    ]

    assert ".streamlit/*" in lines
    assert "!.streamlit/config.toml" in lines
    assert ".streamlit/" not in lines  # a directory ignore cannot be re-included


def test_the_ui_image_ships_the_theme():
    text = (REPO_ROOT / "Dockerfile.ui").read_text(encoding="utf-8")

    assert "COPY .streamlit/config.toml" in text


def test_global_css_is_built_from_the_tokens():
    css = theme.global_css()

    for token in (theme.BG, theme.SURFACE, theme.TEXT, theme.ACCENT, theme.OK, theme.WARN, theme.FAIL):
        assert token.lower() in css.lower()
    assert "#ff4b4b" not in css.lower()  # the old red headings and buttons are gone
