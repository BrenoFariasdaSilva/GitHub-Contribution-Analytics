"""Scoped advanced CSV/JSON tables for the CLI, sharing the dashboard's metric functions."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from contribution_analytics.churn import churn_by_repository, churn_by_type, churn_metrics, concentration
from contribution_analytics.correlation import pr_correlations, spearman_size_rework
from contribution_analytics.hotspots import hotspots
from contribution_analytics.metrics import filter_commits
from contribution_analytics.research import MetricContext, research_tables
from contribution_analytics.rework import historical_sizes, provenance_data, recent_rework, rework_hotspots
from contribution_analytics.survival import half_life, survival_table
from contribution_analytics.workspaces import matching_file_changes


def export_tables(output: Path, tables: dict[str, pd.DataFrame]) -> list[Path]:
    """Write aggregate tables to separate CSV/JSON directories; never write source contents."""
    paths = []
    for name, frame in tables.items():
        csv, json = output / "csv" / f"{name}.csv", output / "json" / f"{name}.json"
        for path in (csv, json):
            path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(csv, index=False)
        frame.to_json(json, orient="records", date_format="iso", indent=2)
        paths.extend([csv, json])
    return paths


def full_history_period(commits: pd.DataFrame, metadata: list, tz: str):
    """Find the earliest available authored/provenance/GitHub date through today's local date."""
    today = pd.Timestamp.now(tz=tz).date()
    dates = [today]
    if not commits.empty:
        dates.append(pd.to_datetime(commits.author_date, utc=True).dt.tz_convert(tz).min().date())
    for item in metadata:
        for row in item.get("rework", {}).get("cohorts", []):
            dates.append(pd.Timestamp(row["at"], unit="s", tz="UTC").tz_convert(tz).date())
        for kind in ("issues", "pulls"):
            for row in item.get("github", {}).get(kind, {}).get("records", []):
                dates.append(pd.Timestamp(row["created_at"]).tz_convert(tz).date())
        for row in item.get("actions", {}).get("records", []):
            dates.append(pd.Timestamp(row["created_at"]).tz_convert(tz).date())
        for row in item.get("github_deep", {}).get("releases", []):
            dates.append(pd.Timestamp(row["published_at"]).tz_convert(tz).date())
    return min(dates), today


def advanced_tables(
    commits: pd.DataFrame,
    files: pd.DataFrame,
    loc: pd.DataFrame,
    metadata: list,
    repos: list[str],
    config: dict,
    start,
    end,
) -> dict[str, pd.DataFrame]:
    """Prepare full-scope tables, with no numeric churn for missing or legacy repositories."""
    tz = str(config["timezone"])
    valid = {item["name"] for item in metadata if item.get("churn_schema") == 2}
    coverage = pd.DataFrame([{"repo": name, "churn_schema_available": name in valid} for name in repos])
    tables = {
        "advanced_metric_coverage": coverage,
        "advanced_metric_scope": pd.DataFrame(
            [
                {
                    "start": start,
                    "end": end,
                    "timezone": tz,
                    "contributors": "all",
                    "include_bots": True,
                    "rework_window_days": 21,
                }
            ]
        ),
    }
    if set(repos).issubset(valid) and repos:
        scoped_commits = filter_commits(commits, repos, None, start, end, False, tz)
        scoped_files = matching_file_changes(files, scoped_commits)
        ranked, stats = concentration(churn_by_repository(scoped_commits, loc, repos, start, end, tz))
        tables.update(
            normalized_churn=pd.DataFrame([churn_metrics(scoped_commits, loc, start, end, tz)]),
            repository_churn=ranked,
            churn_concentration=pd.DataFrame([stats]),
            file_churn=hotspots(scoped_files),
            module_churn=hotspots(scoped_files, "directory"),
            commit_type_churn=churn_by_type(scoped_commits),
        )
    else:
        # Overwrite previous reports instead of leaving a stale successful report in place.
        for key in (
            "normalized_churn",
            "repository_churn",
            "churn_concentration",
            "file_churn",
            "module_churn",
            "commit_type_churn",
        ):
            tables[key] = pd.DataFrame()
    provenance_meta = metadata if config.get("rework_enabled") else []
    events, cohorts, provenance = provenance_data(provenance_meta, repos)
    tables.update(
        provenance_coverage=provenance,
        historical_loc=historical_sizes(provenance_meta, repos, start, end, tz),
        recent_rework=recent_rework(events, provenance, start, end, tz, 21),
        cohort_survival=survival_table(events, cohorts, provenance, start, end, tz),
        code_half_life=half_life(events, cohorts, provenance, start, end, tz),
        file_rework=rework_hotspots(events, start, end, tz, 21, "path"),
        module_rework=rework_hotspots(events, start, end, tz, 21, "directory"),
    )
    deep = metadata if config.get("github_enabled") and config.get("github_deep_enabled") else []
    prs, pr_coverage, bugs, releases = pr_correlations(
        deep, repos, events, cohorts, provenance, commits, start, end, tz
    )
    correlations = [{"scope": "All selected repositories", **spearman_size_rework(prs)}]
    correlations.extend({"scope": name, **spearman_size_rework(group)} for name, group in prs.groupby("repo"))
    tables.update(
        pr_rework=prs,
        pr_correlation=pd.DataFrame(correlations),
        github_deep_coverage=pr_coverage,
        bug_issues=bugs,
        post_release_fixes=releases,
    )
    selected = filter_commits(commits, repos, None, start, end, False, tz)
    research_files = matching_file_changes(files, selected) if {"repo", "sha"}.issubset(files) else files
    tables.update(
        research_tables(
            MetricContext(selected, research_files, loc, metadata, repos, config, start, end, history=commits)
        )
    )
    return tables
