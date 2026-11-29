"""Test contributor lifecycle behavior."""

from datetime import date
from types import SimpleNamespace

import pandas as pd

from contribution_analytics.contributor_lifecycle import contributor_lifecycle


def test_onboarding_does_not_restart_at_filter_and_censors():
    """Verify onboarding does not restart at filter and censors."""
    history = pd.DataFrame(
        {
            "repo": ["r"] * 5,
            "contributor": ["old", "old", "new", "new", "late"],
            "author_date": ["2023-12-01", "2024-01-02", "2024-01-01", "2024-01-02", "2024-02-01"],
        }
    )
    ctx = SimpleNamespace(
        commits=history.iloc[1:],
        history=history,
        humans_only=False,
        timezone="UTC",
        start=date(2024, 1, 1),
        end=date(2024, 2, 2),
    )
    rows = contributor_lifecycle(ctx)
    assert rows.onboarded.tolist() == [1, 1]
    assert rows.retention_30d_pct.iloc[0] == 100
    assert pd.isna(rows.retention_30d_pct.iloc[1])
