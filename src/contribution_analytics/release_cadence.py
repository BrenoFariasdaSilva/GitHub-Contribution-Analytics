"""Published release activity, explicitly not deployment telemetry."""

import pandas as pd


def release_cadence(ctx) -> pd.DataFrame:
    """Count observed published releases and include zero months within the selected scope."""
    rows = []
    months = pd.period_range(ctx.start, ctx.end, freq="M")
    for item in ctx.metadata:
        deep = item.get("github_deep", {})
        coverage = {r["source"]: r["state"] for r in deep.get("coverage", [])}
        if item["name"] not in ctx.repositories or coverage.get("releases") != "available":
            continue
        counts = {}
        for release in deep.get("releases", []):
            local = pd.Timestamp(release["published_at"]).tz_convert(ctx.timezone)
            if ctx.start <= local.date() <= ctx.end:
                month = local.strftime("%Y-%m")
                counts[month] = counts.get(month, 0) + 1
        rows.extend(
            {"repo": item["name"], "month": str(month), "published_releases": counts.get(str(month), 0)}
            for month in months
        )
    return pd.DataFrame(rows)
