"""Snapshot-based issue and pull request lifecycle analytics."""

from __future__ import annotations

import pandas as pd

from contribution_analytics.calendar_dates import calendar_mask
from contribution_analytics.github import snapshot_data


def duration_stats(values: pd.Series, prefix: str) -> dict:
    """Return descriptive quantiles and sample size for nonnegative durations."""
    values = values.dropna()
    values = values[values >= 0]
    return {
        f"{prefix}_n": len(values),
        f"{prefix}_median_hours": values.median(),
        f"{prefix}_p90_hours": values.quantile(0.9),
        f"{prefix}_p95_hours": values.quantile(0.95),
    }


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
        selected = calendar_mask(resolved, ctx.timezone, ctx.start, ctx.end)
        opened = calendar_mask(created, ctx.timezone, ctx.start, ctx.end)
        durations = (resolved - created).dt.total_seconds() / 3600
        snapshot = pd.Timestamp(item["fetched_at"]) if item.get("fetched_at") else pd.NaT
        open_ages = (snapshot - created[group.state.eq("open")]).dt.total_seconds() / 3600
        row = {
            "repo": item["repo"],
            "opened": int(opened.sum()),
            "resolved": int(selected.sum()),
            "currently_open": int(group.state.eq("open").sum()),
            "net_latest_events": int(opened.sum() - selected.sum()),
            **duration_stats(durations[selected], "resolution"),
            **duration_stats(open_ages, "open_age"),
        }
        if kind == "pulls":
            is_merged = group.state.eq("merged") & selected
            row.update(
                merged=int(is_merged.sum()),
                closed_without_merge=int(selected.sum() - is_merged.sum()),
                merge_pct=100 * is_merged.sum() / selected.sum() if selected.sum() else None,
                **duration_stats(durations[is_merged], "merge_cycle"),
            )
        rows.append(row)
    return pd.DataFrame(rows)


def issue_lifecycle(ctx) -> pd.DataFrame:
    """Measure issue closures and backlog age from current snapshots."""
    return lifecycle(ctx, "issues")


def pr_lifecycle(ctx) -> pd.DataFrame:
    """Measure merge cycle time, merge fraction and current PR age."""
    return lifecycle(ctx, "pulls")


def pr_review_lifecycle(ctx) -> pd.DataFrame:
    """Aggregate merged PR details and submitted reviews, reporting sample sizes."""
    rows = []
    for item in ctx.metadata:
        if item["name"] not in ctx.repositories:
            continue
        deep = item.get("github_deep", {})
        if deep.get("state") not in {"available", "partial"}:
            continue
        records = [
            r
            for r in deep.get("pulls", [])
            if ctx.start <= pd.Timestamp(r["merged_at"]).tz_convert(ctx.timezone).date() <= ctx.end
        ]
        if ctx.humans_only:
            humans = {
                r["number"] for r in item.get("github", {}).get("pulls", {}).get("records", []) if not r["is_bot"]
            }
            records = [r for r in records if r["number"] in humans]
        reviewed = [r for r in records if r.get("review_state") == "available"]
        sizes = pd.Series(
            [r["additions"] + r["deletions"] for r in records if r.get("additions") is not None], dtype=float
        )
        row = {
            "repo": item["name"],
            "merged_prs": len(records),
            "size_n": len(sizes),
            "median_pr_churn": sizes.median(),
            "p90_pr_churn": sizes.quantile(0.9),
            "review_covered": len(reviewed),
            "unreviewed_pct": 100 * sum(r["first_review_hours"] is None for r in reviewed) / len(reviewed)
            if reviewed
            else None,
        }
        for field in ("first_review_hours", "review_span_hours", "first_approval_hours", "last_approval_to_merge"):
            row.update(
                duration_stats(pd.Series([r.get(field) for r in reviewed], dtype=float), field.removesuffix("_hours"))
            )
        row["median_reviewers"] = pd.Series([r.get("reviewer_count") for r in reviewed], dtype=float).median()
        row["change_request_events"] = sum(r["change_requests"] for r in reviewed)
        rows.append(row)
    return pd.DataFrame(rows)
