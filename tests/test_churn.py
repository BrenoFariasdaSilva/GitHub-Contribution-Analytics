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
