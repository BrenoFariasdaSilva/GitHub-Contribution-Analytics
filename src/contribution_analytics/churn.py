"""Ordinary-commit churn metrics with explicit denominators and repository identity."""

from __future__ import annotations

from datetime import date

import pandas as pd


def ordinary(commits: pd.DataFrame) -> pd.DataFrame:
    """Select non-merge repository/commit observations, never globally collapse forks."""
    if commits.empty:
        return commits.copy()
    keys = [key for key in ("repo", "sha") if key in commits]
    return commits[~commits.is_merge.astype(bool)].drop_duplicates(keys)


def ratio(numerator: float, denominator: float, scale: float = 1) -> float | None:
    """Represent undefined ratios as missing, not zero."""
    return numerator / denominator * scale if denominator > 0 else None


def churn_metrics(commits: pd.DataFrame, loc: pd.DataFrame, start: date, end: date, tz: str) -> dict:
    """Measure selected ordinary changes; LoC denominator is current tracked physical lines."""
    if end < start:
        raise ValueError("End precedes start")
    data = ordinary(commits)
    added, deleted = (int(data.get(key, pd.Series(dtype=int)).sum()) for key in ("additions", "deletions"))
    churn = added + deleted
    count = len(data)
    active = pd.to_datetime(data.author_date, utc=True).dt.tz_convert(tz).dt.date.nunique() if count else 0
    people = data.contributor.nunique() if count else 0
    size = int(loc.get("physical_loc", pd.Series(dtype=int)).sum())
    days = (end - start).days + 1
    return {
        "additions": added,
        "deletions": deleted,
        "churn": churn,
        "net_growth": added - deleted,
        "ordinary_commit_observations": count,
        "active_days": int(active),
        "contributors": int(people),
        "calendar_days": days,
        "current_loc": size,
        "churn_per_commit": ratio(churn, count),
        "churn_per_day": ratio(churn, days),
        "churn_per_active_day": ratio(churn, active),
        "churn_per_contributor": ratio(churn, people),
        "relative_churn_current_loc_pct": ratio(churn, size, 100),
        "churn_per_kloc": ratio(churn, size, 1000),
        "deletion_ratio_pct": ratio(deleted, churn, 100),
    }


def churn_by_repository(
    commits: pd.DataFrame, loc: pd.DataFrame, names: list[str], start: date, end: date, tz: str
) -> pd.DataFrame:
    """Keep zero-activity repositories and compute ratios from their own denominators."""
    rows = [
        {"repo": name, **churn_metrics(commits[commits.repo == name], loc[loc.repo == name], start, end, tz)}
        for name in names
    ]
    return pd.DataFrame(rows)


def concentration(rows: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Return descending repository shares, Pareto cumulative share and HHI on [0, 1]."""
    ranked = rows.sort_values(["churn", "repo"], ascending=[False, True]).copy()
    total = ranked.churn.sum()
    ranked["churn_share_pct"] = ranked.churn / total * 100 if total else float("nan")
    ranked["cumulative_share_pct"] = ranked.churn_share_pct.cumsum()
    return ranked, {
        "largest_share_pct": float(ranked.churn_share_pct.max()) if total else None,
        "hhi": float((ranked.churn_share_pct / 100).pow(2).sum()) if total else None,
    }


def churn_by_type(commits: pd.DataFrame) -> pd.DataFrame:
    """Group ordinary changes by parsed Conventional Commit type, retaining unknowns."""
    data = ordinary(commits)
    columns = ["commit_type", "commits", "additions", "deletions", "churn", "share_pct"]
    if data.empty:
        return pd.DataFrame(columns=columns)
    result = data.groupby("commit_type", dropna=False, as_index=False).agg(
        commits=("sha", "size"), additions=("additions", "sum"), deletions=("deletions", "sum")
    )
    result["churn"] = result.additions + result.deletions
    total = result.churn.sum()
    result["share_pct"] = result.churn / total * 100 if total else float("nan")
    return result.sort_values("churn", ascending=False)
