"""Descriptive issue backlog extrapolation; no event timeline or uncertainty model."""

import math

import pandas as pd


def backlog_forecast(ctx) -> pd.DataFrame:
    """Forecast from eight complete Monday–Sunday weeks using latest closure dates only."""
    rows = []
    for item in ctx.metadata:
        snapshot = item.get("github", {})
        entry = snapshot.get("issues", {})
        fetched = entry.get("fetched_at", snapshot.get("fetched_at"))
        if item["name"] not in ctx.repositories or entry.get("state") != "available" or not fetched:
            continue
        observed = pd.Timestamp(fetched).tz_convert(ctx.timezone).tz_localize(None).normalize()
        cutoff = min(pd.Timestamp(ctx.end), observed - pd.Timedelta(days=1))
        cutoff -= pd.Timedelta(days=(cutoff.weekday() + 1) % 7)
        lower = cutoff - pd.Timedelta(days=55)
        if lower < pd.Timestamp(ctx.start):
            continue
        records = pd.DataFrame(entry.get("records", []))
        if records.empty:
            opened = closed = backlog = 0
        else:
            if ctx.humans_only:
                records = records[~records.is_bot.astype(bool)]
            created = pd.to_datetime(records.created_at, utc=True, format="mixed").dt.tz_convert(ctx.timezone)
            closed_at = pd.to_datetime(records.closed_at, utc=True, format="mixed").dt.tz_convert(ctx.timezone)
            created = created.dt.tz_localize(None).dt.normalize()
            closed_at = closed_at.dt.tz_localize(None).dt.normalize().where(records.state.eq("closed"))
            opened = int(created.between(lower, cutoff).sum())
            closed = int(closed_at.between(lower, cutoff).sum())
            backlog = int(((created <= cutoff) & (closed_at.isna() | (closed_at > cutoff))).sum())
        rate = (opened - closed) / 8
        for week in range(1, 5):
            rows.append(
                {
                    "repo": item["name"],
                    "baseline_date": cutoff.date(),
                    "baseline_backlog": backlog,
                    "training_weeks": 8,
                    "opened": opened,
                    "closed": closed,
                    "weekly_net": rate,
                    "forecast_week": week,
                    "forecast_date": (cutoff + pd.Timedelta(weeks=week)).date(),
                    "projected_backlog": max(0, math.floor(backlog + week * rate + 0.5)),
                }
            )
    return pd.DataFrame(rows)
