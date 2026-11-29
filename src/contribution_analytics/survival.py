"""Mature-cohort line survival and half-life from first-parent provenance."""

from __future__ import annotations

import math

import pandas as pd

from contribution_analytics.rework import epoch_bounds

HORIZONS = (7, 14, 21, 30, 60, 90)


def survival_table(
    events: pd.DataFrame, cohorts: pd.DataFrame, coverage: pd.DataFrame, start, end, tz: str, horizons=HORIZONS
) -> pd.DataFrame:
    """Compute horizon-specific eligible populations; exclude right-censored introductions."""
    lower, upper = epoch_bounds(start, end, tz)
    rows = []
    for item in coverage.to_dict("records"):
        name = item["repo"]
        for days in horizons:
            row = {
                "repo": name,
                "days": days,
                "eligible_lines": None,
                "removed_lines": None,
                "surviving_lines": None,
                "rework_pct": None,
                "survival_pct": None,
            }
            if item["state"] == "available":
                cutoff = min(upper - 1, int(item["observed_at"]))
                eligible = cohorts[
                    (cohorts.repo == name) & (cohorts["at"] >= lower) & (cohorts["at"] + days * 86400 <= cutoff)
                ]
                removed = events[
                    (events.repo == name)
                    & events.origin.isin(eligible.sha)
                    & (events["at"] - events.origin_at <= days * 86400)
                ]
                total, lost = int(eligible.lines.sum()), int(removed.lines.sum())
                row.update(
                    eligible_lines=total,
                    removed_lines=lost,
                    surviving_lines=total - lost,
                    rework_pct=100 * lost / total if total else None,
                    survival_pct=100 * (total - lost) / total if total else None,
                )
            rows.append(row)
    return pd.DataFrame(rows)


def half_life(
    events: pd.DataFrame, cohorts: pd.DataFrame, coverage: pd.DataFrame, start, end, tz: str, horizon: int = 90
) -> pd.DataFrame:
    """Use a fixed mature population and report the exact elapsed day of its median line removal."""
    lower, upper = epoch_bounds(start, end, tz)
    rows = []
    for item in coverage.to_dict("records"):
        name = item["repo"]
        row = {
            "repo": name,
            "horizon_days": horizon,
            "eligible_lines": None,
            "half_life_days": None,
            "status": "unavailable",
        }
        if item["state"] == "available":
            cutoff = min(upper - 1, int(item["observed_at"]))
            eligible = cohorts[
                (cohorts.repo == name) & (cohorts["at"] >= lower) & (cohorts["at"] + horizon * 86400 <= cutoff)
            ]
            total = int(eligible.lines.sum())
            lost = events[(events.repo == name) & events.origin.isin(eligible.sha)].copy()
            lost["age"] = lost["at"] - lost.origin_at
            lost = lost[lost.age <= horizon * 86400].groupby("age").lines.sum().sort_index().cumsum()
            crossed = lost[lost >= math.ceil(total / 2)]
            row.update(eligible_lines=total, status="no mature lines" if not total else "not reached")
            if total and not crossed.empty:
                row.update(half_life_days=float(crossed.index[0]) / 86400, status="observed")
        rows.append(row)
    return pd.DataFrame(rows)
