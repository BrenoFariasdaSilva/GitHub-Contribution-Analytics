"""Distribution and entropy tests."""

from types import SimpleNamespace

import pandas as pd

from contribution_analytics.change_size import change_sizes


def test_distribution_excludes_merges():
    """Merge observations do not influence percentiles."""
    commits = pd.DataFrame(
        {
            "repo": ["r"] * 3,
            "sha": ["a", "b", "m"],
            "is_merge": [False, False, True],
            "additions": [10, 30, 900],
            "deletions": [0, 0, 0],
        }
    )
    ctx = SimpleNamespace(commits=commits, files=pd.DataFrame({"repo": []}), repositories=["r"])
    row = change_sizes(ctx).iloc[0]
    assert row.median_churn == 20 and row.commits == 2 and row.p90_churn == 28
