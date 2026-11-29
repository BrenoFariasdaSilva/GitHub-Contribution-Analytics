"""Trailing weekly statistical process-control indicators without look-ahead."""

import pandas as pd


def process_control(ctx) -> pd.DataFrame:
    """Use previous eight complete weeks; never include the current observation in its limits."""
    lower = pd.Timestamp(ctx.start)
    lower += pd.Timedelta(days=(-lower.weekday()) % 7)
    upper = min(
        pd.Timestamp(ctx.end), pd.Timestamp.now(tz=ctx.timezone).tz_localize(None).normalize() - pd.Timedelta(days=1)
    )
    upper -= pd.Timedelta(days=(upper.weekday() + 1) % 7)
    weeks = pd.date_range(lower + pd.Timedelta(days=6), upper, freq="W-SUN")
    if len(weeks) < 9 or ctx.commits.empty:
        return pd.DataFrame()
    data = ctx.commits[~ctx.commits.is_merge.astype(bool)].copy()
    dates = pd.to_datetime(data.author_date, utc=True, format="mixed").dt.tz_convert(ctx.timezone)
    days = dates.dt.tz_localize(None).dt.normalize()
    data["week"] = days + pd.to_timedelta(6 - days.dt.weekday, unit="D")
    data["churn"] = data.additions + data.deletions
    grouped = data.groupby(["repo", "week"]).churn.sum()
    result = []
    for repo in ctx.repositories:
        # Only use repositories with observed Git activity in the selected population.
        if repo not in grouped.index.get_level_values(0):
            continue
        series = grouped.loc[repo].reindex(weeks, fill_value=0)
        baseline = series.shift(1).rolling(8, min_periods=8)
        center, deviation = baseline.mean(), baseline.std(ddof=1)
        high = center + 3 * deviation
        low = (center - 3 * deviation).clip(lower=0)
        result.append(
            pd.DataFrame(
                {
                    "repo": repo,
                    "week": weeks,
                    "churn": series.values,
                    "center": center.values,
                    "lower_limit": low.values,
                    "upper_limit": high.values,
                    "signal": ((series > high) | (series < low)).where(center.notna()).values,
                }
            )
        )
    return pd.concat(result, ignore_index=True) if result else pd.DataFrame()
