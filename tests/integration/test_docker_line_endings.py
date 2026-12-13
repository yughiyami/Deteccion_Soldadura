"""Shell scripts copied into Linux images must use LF line endings.

A CRLF checkout (Windows, core.autocrlf=true) turns the shebang into
"#!/bin/sh\r" and the container fails with "exec ...: no such file or directory".
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = sorted((REPO / "docker").glob("*.sh"))


def test_there_are_container_scripts() -> None:
    assert SCRIPTS


def test_container_scripts_have_no_carriage_returns() -> None:
    offenders = [p.name for p in SCRIPTS if b"\r" in p.read_bytes()]
    assert not offenders, offenders


def test_gitattributes_forces_lf_for_shell_scripts() -> None:
    rules = (REPO / ".gitattributes").read_text(encoding="utf-8").split("\n")
    assert any(r.split() == ["*.sh", "text", "eol=lf"] for r in rules)
