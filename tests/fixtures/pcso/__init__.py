"""Saved PCSO pages (captured 2026-12-11, scripts and ASP.NET state stripped)."""

from pathlib import Path

FIXTURES = Path(__file__).parent


def load(name: str) -> str:
    """Return the fixture ``name`` (e.g. ``results_mixed_games.html``) as text."""
    return (FIXTURES / name).read_text(encoding="utf-8")
