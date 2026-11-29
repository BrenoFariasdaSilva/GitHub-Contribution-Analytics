"""Repository-qualified file and directory churn hotspots."""

import pandas as pd


def hotspots(files: pd.DataFrame, level: str = "path") -> pd.DataFrame:
    """Aggregate ordinary nonbinary file observations without merging unrelated repository paths."""
    columns = ["repo", level, "commits", "contributors", "additions", "deletions", "churn", "net_growth"]
    if level not in {"path", "directory"}:
        raise ValueError("Invalid hotspot level")
    if files.empty or not {"additions", "deletions", "is_binary"}.issubset(files.columns):
        return pd.DataFrame(columns=columns)
    data = files[~files.is_merge.astype(bool) & ~files.is_binary.astype(bool)]
    grouped = data.groupby(["repo", level], as_index=False).agg(
        commits=("sha", "nunique"),
        contributors=("contributor", "nunique"),
        additions=("additions", "sum"),
        deletions=("deletions", "sum"),
    )
    return grouped.assign(
        churn=grouped.additions + grouped.deletions, net_growth=grouped.additions - grouped.deletions
    ).sort_values("churn", ascending=False)
