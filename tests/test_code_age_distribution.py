"""Test code age distribution behavior."""

from datetime import date
from types import SimpleNamespace

from contribution_analytics.code_age_distribution import code_age_distribution


def test_surviving_age_ignores_future_removals():
    """Verify surviving age ignores future removals."""
    entry = {
        "state": "available",
        "observed_at": 1704844800,
        "cohorts": [{"sha": "a", "at": 1704067200, "lines": 10}],
        "events": [{"origin": "a", "at": 1704153600, "lines": 2}, {"origin": "a", "at": 1704844800, "lines": 3}],
    }
    ctx = SimpleNamespace(
        repositories=["r"],
        metadata=[{"name": "r", "rework": entry}],
        start=date(2024, 1, 3),
        end=date(2024, 1, 5),
        timezone="UTC",
    )
    result = code_age_distribution(ctx)
    assert result.surviving_lines.sum() == 8
    assert result.surviving_lines.iloc[0] == 8
