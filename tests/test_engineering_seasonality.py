"""Test engineering seasonality behavior."""

from types import SimpleNamespace

import pandas as pd

from contribution_analytics.engineering_seasonality import engineering_seasonality


def test_local_weekday_and_deduplication():
    """Verify local weekday and deduplication."""
    commits = pd.DataFrame({"repo": ["r", "r"], "sha": ["a", "a"], "author_date": ["2024-01-01T01:00:00Z"] * 2})
    result = engineering_seasonality(SimpleNamespace(commits=commits, timezone="America/Sao_Paulo"))
    assert len(result) == 168 and result.commits.sum() == 1
    row = result[result.commits == 1].iloc[0]
    assert (row.weekday, row.hour) == (6, 22)
