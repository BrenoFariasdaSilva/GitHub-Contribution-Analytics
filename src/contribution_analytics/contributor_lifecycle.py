"""First-observed contributor cohorts, with explicit follow-up eligibility."""
import pandas as pd


def contributor_lifecycle(ctx) -> pd.DataFrame:
    """Use earlier collected history to avoid resetting onboarding at the selected start date."""
    if ctx.commits.empty:
        return pd.DataFrame()
    history = ctx.history if ctx.history is not None else ctx.commits
    pairs = ctx.commits[["repo", "contributor"]].dropna().drop_duplicates()
    data = history.merge(pairs, on=["repo", "contributor"], how="inner")
    if ctx.humans_only and "is_bot" in data:
        data = data[~data.is_bot.astype(bool)]
    days = pd.to_datetime(data.author_date, utc=True, format="mixed").dt.tz_convert(ctx.timezone)
    data = data.assign(day=days.dt.tz_localize(None).dt.normalize())
    cutoff = min(pd.Timestamp(ctx.end), pd.Timestamp.now(tz=ctx.timezone).tz_localize(None).normalize())
    data = data[data.day <= cutoff]
    first = data.groupby(["repo", "contributor"]).day.transform("min")
    age = (data.day - first).dt.days
    data = data.assign(first=first, returned=age.between(1, 30))
    cohorts = data.groupby(["repo", "contributor"], as_index=False).agg(first=("first", "min"),
                                                                        returned=("returned", "max"))
    cohorts = cohorts[cohorts["first"].between(pd.Timestamp(ctx.start), cutoff)].copy()
    cohorts["month"] = cohorts["first"].dt.strftime("%Y-%m")
    cohorts["eligible"] = cohorts["first"] + pd.Timedelta(days=30) <= cutoff
    cohorts["retained"] = cohorts.eligible & cohorts.returned
    result = cohorts.groupby(["repo", "month"], as_index=False).agg(
        onboarded=("contributor", "size"), eligible_30d=("eligible", "sum"), retained_30d=("retained", "sum"))
    result["retention_30d_pct"] = 100 * result.retained_30d / result.eligible_30d.where(result.eligible_30d > 0)
    return result
