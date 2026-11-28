"""Regression tests for normalized churn and extraction."""
from datetime import date

import pandas as pd

from contribution_analytics.churn import churn_metrics
from contribution_analytics.git import numstat_records


def test_normalized_churn():
    """Merge rows and zero denominators do not distort normalized measurements."""
    data = pd.DataFrame({"repo": ["a", "a"], "sha": ["1", "2"], "is_merge": [False, True],
                         "author_date": ["2025-01-01", "2025-01-02"], "contributor": ["x", "y"],
                         "additions": [10, 100], "deletions": [5, 100]})
    result = churn_metrics(data, pd.DataFrame({"physical_loc": [100]}), date(2025, 1, 1), date(2025, 1, 3), "UTC")
    assert result["churn"] == 15 and result["churn_per_day"] == 5 and result["churn_per_kloc"] == 150
    assert churn_metrics(data.iloc[:0], pd.DataFrame(), date(2025, 1, 1), date(2025, 1, 1), "UTC")[
        "churn_per_kloc"] is None


def test_numstat_renames_and_exclusions():
    """NUL rename paths and lockfile exclusions preserve real line counts."""
    rows = numstat_records("\n2\t1\t\0old.py\0new.py\0" "7\t0\tyarn.lock\0-\t-\timg.png\0",
                           {"exclude_files": ["yarn.lock"], "exclude_dirs": []})
    assert [(r["path"], r["additions"], r["is_binary"]) for r in rows] == [("new.py", 2, False), ("img.png", 0, True)]


def test_concentration():
    """The Pareto ranking and HHI reflect shares and leave zero totals undefined."""
    from contribution_analytics.churn import concentration

    ranked, stats = concentration(pd.DataFrame({"repo": ["b", "a"], "churn": [20, 80]}))
    assert ranked.repo.tolist() == ["a", "b"] and ranked.cumulative_share_pct.tolist() == [80, 100]
    assert abs(stats["hhi"] - 0.68) < 1e-9
    assert concentration(ranked.assign(churn=0))[1]["hhi"] is None


def test_comparison_coverage():
    """Incomplete groups are not presented as zero-activity projects."""
    from contribution_analytics.comparison import compare_tabs

    data = pd.DataFrame({"repo": ["a"], "sha": ["1"], "is_merge": [False], "is_bot": [False],
                         "author_date": ["2025-01-01"], "contributor": ["x"], "additions": [10], "deletions": [5]})
    loc = pd.DataFrame({"repo": ["a"], "physical_loc": [100]})
    result = compare_tabs({"A": ["a"], "B": ["b"]}, data, loc, [{"name": "a", "churn_schema": 2}],
                          date(2025, 1, 1), date(2025, 1, 2), True, "UTC")
    assert result.churn.iloc[0] == 15 and pd.isna(result.churn.iloc[1])


def test_hotspots_repository_identity():
    """Same path in two repositories remains separate; binaries and merges do not add churn."""
    from contribution_analytics.hotspots import hotspots

    files = pd.DataFrame({"repo": ["a", "b", "a"], "path": ["x.py"] * 3, "directory": ["."] * 3,
                          "sha": ["x", "x", "m"], "contributor": ["u"] * 3, "is_merge": [False, False, True],
                          "is_binary": [False] * 3, "additions": [2, 4, 100], "deletions": [1, 1, 100]})
    assert hotspots(files).churn.tolist() == [5, 3]
    assert hotspots(files, "directory").repo.tolist() == ["b", "a"]


def test_commit_type_churn():
    """Unknown messages are retained and merge changes are excluded."""
    from contribution_analytics.churn import churn_by_type

    data = pd.DataFrame({"repo": ["a"] * 3, "sha": ["1", "2", "3"], "is_merge": [False, False, True],
                         "commit_type": ["fix", "nonconventional", "feat"],
                         "additions": [10, 2, 100], "deletions": [3, 1, 100]})
    assert churn_by_type(data).churn.tolist() == [13, 3]
