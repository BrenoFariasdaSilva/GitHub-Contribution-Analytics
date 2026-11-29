"""Distribution-based change metrics from ordinary commit observations."""

from __future__ import annotations

import math

import pandas as pd

from contribution_analytics.churn import ordinary


def change_sizes(ctx) -> pd.DataFrame:
    """Return repository-level quantiles, IQR and scope breadth; undefined quantiles remain null."""
    commits = ordinary(ctx.commits)
    rows = []
    for repo in ctx.repositories:
        group = commits[commits.repo == repo]
        churn = group.additions + group.deletions
        count = len(group)
        row = {
            "repo": repo,
            "commits": count,
            "mean_churn": churn.mean(),
            "median_churn": churn.median(),
            "p75_churn": churn.quantile(0.75),
            "p90_churn": churn.quantile(0.90),
            "p95_churn": churn.quantile(0.95),
            "iqr": churn.quantile(0.75) - churn.quantile(0.25),
            "large_commits_500": int((churn >= 500).sum()),
            "large_commit_pct": 100 * (churn >= 500).sum() / count if count else None,
        }
        if "files_changed" in group:
            row["median_files"] = group.files_changed.median()
        files = ctx.files[ctx.files.repo == repo] if "repo" in ctx.files else ctx.files
        if {"additions", "deletions", "path", "directory"}.issubset(files.columns):
            files = files[files.sha.isin(group.sha)].copy()
            row["median_modules"] = files.groupby("sha").directory.nunique().reindex(group.sha, fill_value=0).median()
            files["churn"] = files.additions + files.deletions
            entropy = []
            for _, changes in files.groupby("sha"):
                weights = changes.groupby("path").churn.sum()
                weights = weights[weights > 0]
                if not weights.empty:
                    entropy.append(-sum(p * math.log2(p) for p in weights / weights.sum()))
            row["median_change_entropy_bits"] = pd.Series(entropy, dtype=float).median()
        rows.append(row)
    return pd.DataFrame(rows)
