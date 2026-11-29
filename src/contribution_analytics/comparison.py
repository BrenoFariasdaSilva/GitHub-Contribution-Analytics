"""Compare configured repository groups with a shared date range and bot policy."""

from datetime import date

import pandas as pd

from contribution_analytics.churn import churn_by_repository, churn_metrics, concentration
from contribution_analytics.github import filter_events, snapshot_data
from contribution_analytics.metrics import filter_commits
from contribution_analytics.rework import provenance_data, recent_rework
from contribution_analytics.survival import survival_table


def compare_tabs(
    tabs: dict,
    commits: pd.DataFrame,
    loc: pd.DataFrame,
    metadata: list,
    start: date,
    end: date,
    humans: bool,
    tz: str,
    *,
    rework_enabled: bool = False,
    github_enabled: bool = False,
    window: int = 21,
) -> pd.DataFrame:
    """Return comparable tab metrics and coverage, excluding incomplete groups from numeric comparisons."""
    available = {item["name"] for item in metadata if item.get("churn_schema") == 2}
    rows = []
    for tab, names in tabs.items():
        covered = len(set(names) & available)
        row = {
            "tab": tab,
            "repositories": len(names),
            "covered": covered,
            "shallow_repositories": sum(bool(item.get("is_shallow")) for item in metadata if item["name"] in names),
            "stale_repositories": sum(
                str(item.get("cache_status", "")).startswith("stale") for item in metadata if item["name"] in names
            ),
        }
        if covered != len(names):
            rows.append(row)
            continue
        scoped = filter_commits(commits, names, None, start, end, humans, tz)
        size = loc[loc.repo.isin(names)]
        by_repo = churn_by_repository(scoped, size, names, start, end, tz)
        _, stats = concentration(by_repo)
        row.update(churn_metrics(scoped, size, start, end, tz), **stats, unique_commits=int(scoped.sha.nunique()))
        events, cohorts, coverage = provenance_data(metadata if rework_enabled else [], names)
        row["provenance_covered"] = int(coverage.state.eq("available").sum())
        if row["provenance_covered"] == len(names):
            recent = recent_rework(events, coverage, start, end, tz, window)
            survival = survival_table(events, cohorts, coverage, start, end, tz, [window])
            deleted, eligible = recent.deleted_lines.sum(), survival.eligible_lines.sum()
            row["recent_rework_period_complete"] = bool(recent.period_coverage.eq("complete").all())
            if recent.deleted_lines.notna().all():
                row["recent_rework_pct"] = recent.recent_deleted_lines.sum() / deleted * 100 if deleted else None
            row["cohort_survival_pct"] = survival.surviving_lines.sum() / eligible * 100 if eligible else None
            row["mature_cohort_lines"] = int(eligible)
        for kind in ("issues", "pulls"):
            records, source_coverage = snapshot_data(metadata, names, kind, github_enabled)
            row[f"{kind}_covered"] = sum(item["state"] == "available" for item in source_coverage)
            if row[f"{kind}_covered"] == len(names):
                lifecycle = filter_events(records, kind, tz, start, end, humans_only=humans)
                for event in ["Opened", "Closed", "Merged"] if kind == "pulls" else ["Opened", "Closed"]:
                    row[f"{kind}_{event.lower()}"] = int(lifecycle.event.eq(event).sum())
        rows.append(row)
    return pd.DataFrame(rows)
