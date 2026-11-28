"""Compare configured repository groups with a shared date range and bot policy."""
from datetime import date

import pandas as pd

from contribution_analytics.churn import churn_by_repository, churn_metrics, concentration
from contribution_analytics.metrics import filter_commits


def compare_tabs(tabs: dict, commits: pd.DataFrame, loc: pd.DataFrame, metadata: list,
                 start: date, end: date, humans: bool, tz: str) -> pd.DataFrame:
    """Return comparable tab metrics and coverage, excluding incomplete groups from numeric comparisons."""
    available = {item["name"] for item in metadata if item.get("churn_schema") == 2}
    rows = []
    for tab, names in tabs.items():
        covered = len(set(names) & available)
        row = {"tab": tab, "repositories": len(names), "covered": covered}
        if covered != len(names):
            rows.append(row)
            continue
        scoped = filter_commits(commits, names, None, start, end, humans, tz)
        size = loc[loc.repo.isin(names)]
        by_repo = churn_by_repository(scoped, size, names, start, end, tz)
        _, stats = concentration(by_repo)
        rows.append({**row, **churn_metrics(scoped, size, start, end, tz), **stats,
                     "unique_commits": int(scoped.sha.nunique())})
    return pd.DataFrame(rows)
