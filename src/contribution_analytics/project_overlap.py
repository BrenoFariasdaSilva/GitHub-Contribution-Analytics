"""Cross-project identity overlap under existing configured exact Git aliases."""

from itertools import combinations

import pandas as pd

from contribution_analytics.metrics import filter_commits


def project_overlap(tabs: dict, commits: pd.DataFrame, metadata: list, start, end, humans: bool, tz: str):
    """Return pairwise Jaccard and coverage; incomplete populations never imply no overlap."""
    data = filter_commits(commits, None, None, start, end, humans, tz)
    known = {
        item["name"]
        for item in metadata
        if item.get("churn_schema") == 2
        and not item.get("is_shallow")
        and not str(item.get("cache_status", "")).startswith("stale")
    }
    by_repo = {repo: set(group.contributor.dropna()) for repo, group in data.groupby("repo")}
    populations = {tab: set().union(*(by_repo.get(repo, set()) for repo in repos)) for tab, repos in tabs.items()}
    rows = []
    for a, b in combinations(sorted(tabs), 2):
        first, second = populations[a], populations[b]
        complete = set(tabs[a] + tabs[b]).issubset(known)
        overlap, union = len(first & second), len(first | second)
        rows.append(
            {
                "project_a": a,
                "project_b": b,
                "state": "available" if complete else "partial",
                "contributors_a": len(first) if complete else None,
                "contributors_b": len(second) if complete else None,
                "shared_contributors": overlap if complete else None,
                "union_contributors": union if complete else None,
                "jaccard_pct": 100 * overlap / union if complete and union else None,
            }
        )
    return pd.DataFrame(
        rows,
        columns=[
            "project_a",
            "project_b",
            "state",
            "contributors_a",
            "contributors_b",
            "shared_contributors",
            "union_contributors",
            "jaccard_pct",
        ],
    )
