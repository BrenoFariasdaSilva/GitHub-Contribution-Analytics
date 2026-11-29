"""Bounded repository-local temporal co-change relationships."""

from __future__ import annotations

from collections import Counter
from itertools import combinations

import pandas as pd

from contribution_analytics.churn import ordinary


def temporal_coupling(ctx, level: str = "path") -> pd.DataFrame:
    """Co-change support, Jaccard and conditional rates; omit commits touching over 100 paths."""
    if not {"repo", "sha", level}.issubset(ctx.files.columns):
        return pd.DataFrame()
    commits = ordinary(ctx.commits)
    data = ctx.files.merge(commits[["repo", "sha"]], on=["repo", "sha"], how="inner")
    rows = []
    for repo, group in data.groupby("repo"):
        counts, pairs = Counter(), Counter()
        skipped = 0
        for _, changes in group.groupby("sha"):
            paths = sorted(set(changes[level].dropna()))
            if len(paths) > 100:
                skipped += 1
                continue
            counts.update(paths)
            pairs.update(combinations(paths, 2))
        for (a, b), n in pairs.most_common():
            if n < 2:
                continue
            rows.append(
                {
                    "repo": repo,
                    "file_a": a,
                    "file_b": b,
                    "cochanges": n,
                    "jaccard": n / (counts[a] + counts[b] - n),
                    "p_b_given_a": n / counts[a],
                    "p_a_given_b": n / counts[b],
                    "large_commits_excluded": skipped,
                }
            )
    return pd.DataFrame(rows)


def module_coupling(ctx) -> pd.DataFrame:
    """Aggregate co-change over distinct directories rather than file paths."""
    return temporal_coupling(ctx, "directory").rename(columns={"file_a": "module_a", "file_b": "module_b"})
