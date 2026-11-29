"""Trailing robust churn baselines; no look-ahead or machine-learning dependency."""

from __future__ import annotations

import pandas as pd

from contribution_analytics.churn import ordinary


def churn_anomalies(ctx) -> pd.DataFrame:
    """Use complete local calendar weeks and eight preceding observations per repository."""
    data = ordinary(ctx.commits).copy()
    if data.empty:
        return pd.DataFrame()
    dates = pd.to_datetime(data.author_date, utc=True).dt.tz_convert(ctx.timezone).dt.tz_localize(None)
    data["week"] = dates.dt.to_period("W-SUN").dt.start_time
    data["churn"] = data.additions + data.deletions
    weeks = pd.date_range(pd.Timestamp(ctx.start), pd.Timestamp(ctx.end) - pd.Timedelta(days=6), freq="W-MON")
    rows = []
    for repo, group in data.groupby("repo"):
        # Weeks before the first observed commit are not presumed inactive.
        eligible = weeks[weeks >= group.week.min()]
        series = group.groupby("week").churn.sum().reindex(eligible, fill_value=0)
        for index, (week, churn) in enumerate(series.items()):
            history = series.iloc[max(0, index - 8) : index]
            median = history.median() if len(history) == 8 else None
            mad = (history - median).abs().median() if median is not None else None
            score = 0.67448975 * (churn - median) / mad if mad else None
            rows.append(
                {
                    "repo": repo,
                    "week": week.date(),
                    "churn": int(churn),
                    "baseline_median": median,
                    "mad": mad,
                    "robust_z": score,
                    "anomaly": abs(score) >= 3.5 if score is not None else None,
                    "baseline_weeks": len(history),
                }
            )
    return pd.DataFrame(rows)
