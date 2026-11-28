from __future__ import annotations

import json
from datetime import date, timedelta
from html import escape
from itertools import pairwise
from pathlib import Path
from typing import Any

import pandas as pd

from contribution_analytics.branding import Branding
from contribution_analytics.github import KINDS, github_events, snapshot_data, snapshot_summary
from contribution_analytics.privacy import public_metadata


def initial_repositories(available: list[str], requested: list[str], explicitly_empty: bool) -> list[str]:
    """Restore an explicit empty selection across browser refreshes."""
    if explicitly_empty:
        return []
    selected = [repo for repo in requested if repo in available]
    return selected or available


def filter_commits(
    commits: pd.DataFrame,
    repos: list[str] | None = None,
    contributors: list[str] | None = None,
    start: date | None = None,
    end: date | None = None,
    humans_only: bool = False,
    timezone: str = "UTC",
) -> pd.DataFrame:
    """Filter commits by repository, contributor, local authored date, and bot status."""
    data = commits.copy()
    if repos is not None:
        data = data[data.repo.isin(repos)]
    if contributors is not None:
        data = data[data.contributor.isin(contributors)]
    if humans_only:
        data = data[~data.is_bot.astype(bool)]
    if start or end:
        local_dates = pd.to_datetime(data.author_date, utc=True).dt.tz_convert(timezone).dt.date
        if start:
            data = data[local_dates >= start]
            local_dates = local_dates.loc[data.index]
        if end:
            data = data[local_dates <= end]
    return data


def commit_daily(commits: pd.DataFrame, timezone: str = "UTC") -> pd.DataFrame:
    """Aggregate unique commits and ordinary churn by configured local authored day."""
    if commits.empty:
        return pd.DataFrame(columns=["date", "commits", "additions", "deletions", "churn"])
    data = commits.assign(date=pd.to_datetime(commits.author_date, utc=True).dt.tz_convert(timezone).dt.date)
    if "is_merge" in data:
        data.loc[data.is_merge.astype(bool), ["additions", "deletions"]] = 0
    return (
        data.groupby("date", as_index=False)
        .agg(commits=("sha", "nunique"), additions=("additions", "sum"), deletions=("deletions", "sum"))
        .assign(churn=lambda x: x.additions + x.deletions)
    )


def contribution_streaks(
    daily: pd.DataFrame, year: int | None = None, timezone: str = "UTC", as_of: date | None = None
) -> dict[str, Any]:
    """Calculate active-day and contiguous streaks in the local timezone."""
    if daily.empty:
        return {
            "active_days": 0,
            "longest_streak": 0,
            "current_streak": 0,
            "most_active_day": None,
            "average_active_day": 0,
        }
    dates = pd.to_datetime(daily.date)
    if year:
        daily = daily[dates.dt.year == year].copy()
        dates = pd.to_datetime(daily.date)
    if daily.empty:
        return {
            "active_days": 0,
            "longest_streak": 0,
            "current_streak": 0,
            "most_active_day": None,
            "average_active_day": 0,
        }
    ordered = sorted(dates.dt.date.unique())
    longest = current = 1
    for previous, today in pairwise(ordered):
        current = current + 1 if (today - previous).days == 1 else 1
        longest = max(longest, current)
    today = as_of or pd.Timestamp.now(tz=timezone).date()
    running = 0
    cursor = today
    active = set(ordered)
    while cursor in active:
        running += 1
        cursor -= timedelta(days=1)
    peak = daily.loc[daily.commits.idxmax()]
    return {
        "active_days": len(ordered),
        "longest_streak": longest,
        "current_streak": running,
        "most_active_day": str(peak.date),
        "average_active_day": float(daily.commits.mean()),
    }


def summary(commits: pd.DataFrame, files: pd.DataFrame, loc: pd.DataFrame, timezone: str = "UTC") -> dict[str, Any]:
    """Return headline metrics in local time while excluding merge churn."""
    ordinary = commits[~commits.is_merge.astype(bool)] if not commits.empty else commits
    daily = commit_daily(commits, timezone)
    authored = pd.to_datetime(commits.author_date, utc=True).dt.tz_convert(timezone) if not commits.empty else None
    return {
        "commits": int(commits.sha.nunique()) if not commits.empty else 0,
        "contributors": int(commits.contributor.nunique()) if not commits.empty else 0,
        "active_contributors": int(
            commits[commits.author_date >= commits.author_date.max() - timedelta(days=90)].contributor.nunique()
        )
        if not commits.empty
        else 0,
        "merge_commits": int(commits.is_merge.astype(bool).sum()) if not commits.empty else 0,
        "additions": int(ordinary.additions.sum()) if not ordinary.empty else 0,
        "deletions": int(ordinary.deletions.sum()) if not ordinary.empty else 0,
        "churn": int(ordinary.additions.sum() + ordinary.deletions.sum()) if not ordinary.empty else 0,
        "files": int(loc.drop_duplicates(["repo", "path"]).shape[0]) if not loc.empty and "repo" in loc else 0,
        "loc": int(loc.physical_loc.sum()) if not loc.empty else 0,
        "languages": int(loc.language.nunique()) if not loc.empty else 0,
        "first_commit": str(authored.min().date()) if authored is not None else "Unavailable",
        "last_commit": str(authored.max().date()) if authored is not None else "Unavailable",
        "average_daily_commits": float(daily.commits.mean()) if not daily.empty else 0.0,
    }


def export_all(
    root: Path,
    commits: pd.DataFrame,
    files: pd.DataFrame,
    loc: pd.DataFrame,
    metadata: list[dict[str, Any]],
    branding: Branding,
    timezone: str = "UTC",
    *,
    output_dir: Path | None = None,
    github_enabled: bool = True,
    repositories: list[str] | None = None,
) -> list[Path]:
    """Write CSV, JSON, and HTML exports with escaped text and redacted paths."""
    output = output_dir if output_dir is not None else root / "exports"
    csv_dir, json_dir, reports = (output / name for name in ("csv", "json", "reports"))
    for directory in (csv_dir, json_dir, reports):
        directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, frame in {"commit_history": commits, "file_changes": files, "current_loc": loc}.items():
        csv_path = csv_dir / f"{name}.csv"
        json_path = json_dir / f"{name}.json"
        frame.to_csv(csv_path, index=False)
        frame.to_json(json_path, orient="records", date_format="iso", indent=2)
        written.extend([csv_path, json_path])
    overall = summary(commits, files, loc, timezone)
    github_summary = {}
    names = repositories if repositories is not None else [item["name"] for item in metadata]
    for kind in KINDS:
        records, coverage = snapshot_data(metadata, names, kind, github_enabled)
        github_summary[kind] = {**snapshot_summary(records, coverage, kind), "coverage": coverage}
        label = "github_issues" if kind == "issues" else "github_pull_requests"
        for suffix, frame in [("", records), ("_events", github_events(records, kind, timezone)),
                              ("_coverage", pd.DataFrame(coverage))]:
            csv_path = csv_dir / f"{label}{suffix}.csv"
            json_path = json_dir / f"{label}{suffix}.json"
            frame.to_csv(csv_path, index=False)
            frame.to_json(json_path, orient="records", date_format="iso", indent=2)
            written.extend([csv_path, json_path])
    report = reports / f"{branding.slug}-executive-summary.html"
    html = (
        f"<html><body><h1>{escape(branding.title)}</h1><h2>Local Git analysis</h2>"
        f"<pre>{escape(pd.Series(overall).to_string())}</pre>"
        f"<h2>GitHub issues and pull requests (snapshot, see coverage)</h2>"
        f"<pre>{escape(json.dumps(github_summary, indent=2, ensure_ascii=False))}</pre></body></html>"
    )
    report.write_text(html, encoding="utf-8")
    metadata_path = json_dir / "analysis_metadata.json"
    metadata_path.write_text(
        pd.Series({"repositories": public_metadata(metadata), "summary": overall, "github": github_summary}).to_json(
            indent=2
        ),
        encoding="utf-8",
    )
    return written + [report, metadata_path]
