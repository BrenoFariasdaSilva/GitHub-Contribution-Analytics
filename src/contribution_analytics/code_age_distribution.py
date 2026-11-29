"""Age distribution of surviving lines from existing first-parent provenance."""

from collections import Counter

import pandas as pd

from contribution_analytics.rework import epoch_bounds

BUCKETS = ((7, "0–6 days"), (30, "7–29 days"), (90, "30–89 days"), (365, "90–364 days"), (float("inf"), "365+ days"))


def code_age_distribution(ctx) -> pd.DataFrame:
    """Subtract only removals observed by cutoff; do not count future removals."""
    _, upper = epoch_bounds(ctx.start, ctx.end, ctx.timezone)
    rows = []
    for item in ctx.metadata:
        entry = item.get("rework", {})
        if item["name"] not in ctx.repositories or entry.get("state") != "available":
            continue
        cutoff = min(upper - 1, int(entry["observed_at"]))
        removed = Counter()
        for event in entry.get("events", []):
            if event["at"] <= cutoff:
                removed[event["origin"]] += event["lines"]
        counts = Counter()
        for cohort in entry.get("cohorts", []):
            if cohort["at"] > cutoff:
                continue
            remaining = cohort["lines"] - removed[cohort["sha"]]
            if remaining < 0:
                raise ValueError("Inconsistent line provenance")
            age = (cutoff - cohort["at"]) / 86400
            bucket = next(name for boundary, name in BUCKETS if age < boundary)
            counts[bucket] += remaining
        total = sum(counts.values())
        if total:
            rows.extend(
                {
                    "repo": item["name"],
                    "as_of": pd.Timestamp(cutoff, unit="s", tz="UTC").isoformat(),
                    "age_bucket": label,
                    "surviving_lines": counts[label],
                    "share_pct": 100 * counts[label] / total,
                }
                for _, label in BUCKETS
            )
    return pd.DataFrame(rows)
