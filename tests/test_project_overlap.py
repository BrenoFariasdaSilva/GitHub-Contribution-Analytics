"""Test project overlap behavior."""

from datetime import date

import pandas as pd

from contribution_analytics.project_overlap import project_overlap


def test_project_overlap_and_missing_coverage():
    """Verify project overlap and missing coverage."""
    commits = pd.DataFrame(
        {
            "repo": ["r", "r", "s", "s"],
            "contributor": ["a", "b", "a", "c"],
            "author_date": ["2024-01-01"] * 4,
            "is_bot": False,
        }
    )
    tabs = {"one": ["r"], "two": ["s"]}
    args = (date(2024, 1, 1), date(2024, 1, 2), False, "UTC")
    meta = [{"name": name, "churn_schema": 2} for name in ["r", "s"]]
    row = project_overlap(tabs, commits, meta, *args).iloc[0]
    assert row.shared_contributors == 1 and row.jaccard_pct == 100 / 3
    assert project_overlap(tabs, commits, meta[:1], *args).shared_contributors.isna().all()
