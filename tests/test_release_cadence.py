"""Test release cadence behavior."""

from datetime import date
from types import SimpleNamespace

from contribution_analytics.release_cadence import release_cadence


def test_release_coverage_and_zero_months():
    """Verify release coverage and zero months."""
    deep = {
        "coverage": [{"source": "releases", "state": "available"}],
        "releases": [{"published_at": "2024-01-31T23:00:00Z"}],
    }
    ctx = SimpleNamespace(
        repositories=["r"],
        timezone="UTC",
        start=date(2024, 1, 1),
        end=date(2024, 2, 29),
        metadata=[{"name": "r", "github_deep": deep}],
    )
    assert release_cadence(ctx).published_releases.tolist() == [1, 0]
    deep["coverage"] = []
    assert release_cadence(ctx).empty
