"""Snapshot-based issue and pull request lifecycle analytics."""
from __future__ import annotations

import pandas as pd

from contribution_analytics.github import snapshot_data


def duration_stats(values: pd.Series, prefix: str) -> dict:
    """Return descriptive quantiles and sample size for nonnegative durations."""
    values = values.dropna()
    values = values[values >= 0]
    return {f"{prefix}_n": len(values), f"{prefix}_median_hours": values.median(),
            f"{prefix}_p90_hours": values.quantile(.9), f"{prefix}_p95_hours": values.quantile(.95)}


def lifecycle(ctx, kind: str) -> pd.DataFrame:
    """Summarize closures in period and open age at each repository's actual snapshot."""
    records, coverage = snapshot_data(ctx.metadata, ctx.repositories, kind, True)
    if ctx.humans_only:
        records = records[~records.is_bot.astype(bool)]
    rows = []
    for item in coverage:
        if item["state"] != "available":
            continue
        group = records[records.repo == item["repo"]].copy()
        created = pd.to_datetime(group.created_at, utc=True, format="mixed")
        closed = pd.to_datetime(group.closed_at, utc=True, format="mixed")
        merged = pd.to_datetime(group.merged_at, utc=True, format="mixed")
        resolved = merged.fillna(closed) if kind == "pulls" else closed
        selected = resolved.dt.tz_convert(ctx.timezone).dt.date.between(ctx.start, ctx.end)
        opened = created.dt.tz_convert(ctx.timezone).dt.date.between(ctx.start, ctx.end)
        durations = (resolved - created).dt.total_seconds() / 3600
        snapshot = pd.Timestamp(item["fetched_at"]) if item.get("fetched_at") else pd.NaT
        open_ages = (snapshot - created[group.state.eq("open")]).dt.total_seconds() / 3600
        row = {"repo": item["repo"], "opened": int(opened.sum()), "resolved": int(selected.sum()),
               "currently_open": int(group.state.eq("open").sum()),
               "net_latest_events": int(opened.sum() - selected.sum()),
               **duration_stats(durations[selected], "resolution"), **duration_stats(open_ages, "open_age")}
        if kind == "pulls":
            is_merged = group.state.eq("merged") & selected
            row.update(merged=int(is_merged.sum()), closed_without_merge=int(selected.sum() - is_merged.sum()),
                       merge_pct=100 * is_merged.sum() / selected.sum() if selected.sum() else None,
                       **duration_stats(durations[is_merged], "merge_cycle"))
        rows.append(row)
    return pd.DataFrame(rows)


def issue_lifecycle(ctx) -> pd.DataFrame:
    """Measure issue closures and backlog age from current snapshots."""
    return lifecycle(ctx, "issues")
