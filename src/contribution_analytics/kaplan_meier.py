"""Weighted Kaplan–Meier line survival using grouped removal and censoring counts."""

from __future__ import annotations

from collections import Counter

import pandas as pd

from contribution_analytics.rework import epoch_bounds, provenance_data


def estimate(removals: Counter, censored: Counter) -> list[dict]:
    """Process tied deaths before censoring; return step survival and at-risk counts."""
    risk = sum(removals.values()) + sum(censored.values())
    if not risk:
        return []
    survival = 1.0
    rows = [{"age_days": 0.0, "at_risk": risk, "removed": 0, "censored": 0, "survival": survival}]
    for age in sorted(removals.keys() | censored.keys()):
        deaths, cens = removals[age], censored[age]
        if risk <= 0 or deaths + cens > risk:
            raise ValueError("Inconsistent survival risk set")
        survival *= 1 - deaths / risk
        rows.append(
            {"age_days": age / 86400, "at_risk": risk, "removed": deaths, "censored": cens, "survival": survival}
        )
        risk -= deaths + cens
    return rows


def kaplan_meier(ctx) -> pd.DataFrame:
    """Estimate line survival for introductions in period, censoring at observation cutoff."""
    events, cohorts, coverage = provenance_data(ctx.metadata, ctx.repositories)
    lower, upper = epoch_bounds(ctx.start, ctx.end, ctx.timezone)
    rows = []
    for item in coverage.to_dict("records"):
        if item["state"] != "available":
            continue
        repo = item["repo"]
        cutoff = min(upper - 1, int(item["observed_at"]))
        selected = cohorts[(cohorts.repo == repo) & cohorts["at"].between(lower, cutoff)]
        observed = events[(events.repo == repo) & (events["at"] <= cutoff)]
        removals, censored = Counter(), Counter()
        by_origin = {key: group for key, group in observed.groupby("origin")}
        for cohort in selected.to_dict("records"):
            lost = 0
            for event in by_origin.get(cohort["sha"], pd.DataFrame()).to_dict("records"):
                age = int(event["at"] - cohort["at"])
                if age < 0:
                    raise ValueError("Negative provenance age")
                removals[age] += int(event["lines"])
                lost += int(event["lines"])
            remaining = int(cohort["lines"]) - lost
            if remaining < 0:
                raise ValueError("More removed than introduced lines")
            if remaining:
                censored[cutoff - int(cohort["at"])] += remaining
        rows.extend({"repo": repo, **row} for row in estimate(removals, censored))
    return pd.DataFrame(rows)
