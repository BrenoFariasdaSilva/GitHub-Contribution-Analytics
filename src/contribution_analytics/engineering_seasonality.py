"""Local-calendar engineering activity patterns."""
import pandas as pd


def engineering_seasonality(ctx) -> pd.DataFrame:
    """Include all 168 weekday/hour cells for repositories with selected observations."""
    if ctx.commits.empty:
        return pd.DataFrame()
    data = ctx.commits.drop_duplicates(["repo", "sha"])
    dates = pd.to_datetime(data.author_date, utc=True, format="mixed").dt.tz_convert(ctx.timezone)
    counts = data.assign(weekday=dates.dt.weekday, hour=dates.dt.hour).groupby(["repo", "weekday", "hour"]).size()
    index = pd.MultiIndex.from_product([sorted(data.repo.unique()), range(7), range(24)],
                                       names=["repo", "weekday", "hour"])
    result = counts.reindex(index, fill_value=0).rename("commits").reset_index()
    totals = result.groupby("repo").commits.transform("sum")
    result["share_pct"] = 100 * result.commits / totals.where(totals > 0)
    return result
