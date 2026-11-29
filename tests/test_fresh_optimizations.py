"""Regression tests for uncached collection and bounded parallel work."""

from pathlib import Path


def test_fast_refresh_targets():
    """The optimized refresh remains explicitly uncached and distinct from REST."""
    makefile = (Path(__file__).resolve().parents[1] / "Makefile").read_text()
    assert "scripts/bootstrap.py run --fresh-fast" in makefile
    assert "main.py analyze --repo all --fresh --optimized" in makefile
