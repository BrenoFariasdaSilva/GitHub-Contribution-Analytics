"""Contributor activity from cached local Git and GitHub observations, without API calls."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import pandas as pd

from contribution_analytics.calendar_dates import calendar_mask
from contribution_analytics.github import snapshot_data
from contribution_analytics.research import MetricContext, history_coverage

CATEGORIES = ("Commits", "Code review", "Issues", "Pull requests")
NOREPLY = re.compile(r"(?:[0-9]+\+)?([a-z0-9-]+(?:\[bot\])?)@users\.noreply\.github\.com", re.I)


@dataclass(frozen=True)
class ActivitySource:
    """A cached event population with per-repository collection coverage."""

    records: pd.DataFrame
    states: tuple[str, ...]

    @property
    def state(self) -> str:
        """Summarize coverage without interpreting missing records as zero."""
        if self.states and all(state == "available" for state in self.states):
            return "available"
        if any(state in {"available", "partial"} for state in self.states):
            return "partial"
        return "unavailable"


def is_bot_login(login: str, patterns: list[str]) -> bool:
    """Recognize configured bot patterns in GitHub reviewer identities."""
    return login.casefold().endswith("[bot]") or any(p.casefold() in login.casefold() for p in patterns if p)


def noreply_logins(commits: pd.DataFrame, contributor: str | None) -> list[str]:
    """Suggest GitHub login links only from explicit GitHub noreply email addresses."""
    if contributor is None or "author_email" not in commits:
        return []
    emails = commits.loc[commits.contributor == contributor, "author_email"].dropna().unique()
    matches = (NOREPLY.fullmatch(str(email).strip()) for email in emails)
    return sorted({match.group(1).casefold() for match in matches if match})


def reviewed_pull_requests(ctx: MetricContext) -> ActivitySource:
    """Count review identities on merged PRs, dated by merge (not submission time)."""
    records = []
    states = []
    by_repo = {item["name"]: item for item in ctx.metadata}
    enabled = ctx.config.get("github_enabled") and ctx.config.get("github_deep_enabled")
    for repo in ctx.repositories:
        entry = by_repo.get(repo, {})
        snapshot = entry.get("github", {}).get("pulls", {})
        deep = entry.get("github_deep", {})
        if not enabled or snapshot.get("state") != "available":
            states.append("unavailable")
            continue
        merged = {row["number"]: row for row in snapshot.get("records", []) if row["state"] == "merged"}
        details = {row["number"]: row for row in deep.get("pulls", [])}
        covered = 0
        for number, pr in merged.items():
            detail = details.get(number, {})
            logins = detail.get("reviewer_logins")
            if detail.get("review_state") != "available" or not isinstance(logins, list) or not pr.get("merged_at"):
                continue
            covered += 1
            author = str(pr["author"]).casefold()
            for login in {str(value).casefold() for value in logins if isinstance(value, str) and value} - {author}:
                if ctx.humans_only and is_bot_login(login, ctx.config.get("bot_patterns", [])):
                    continue
                records.append(
                    {"repo": repo, "number": number, "author": login, "date": pr["merged_at"], "pr_author": author}
                )
        states.append("available" if covered == len(merged) else "partial" if covered else "unavailable")
    frame = pd.DataFrame(records, columns=["repo", "number", "author", "date", "pr_author"])
    return ActivitySource(frame, tuple(states))


def activity_sources(ctx: MetricContext) -> dict[str, ActivitySource]:
    """Build GitHub activity populations with separate coverage for each category."""
    sources = {"Code review": reviewed_pull_requests(ctx)}
    for label, kind in (("Issues", "issues"), ("Pull requests", "pulls")):
        records, coverage = snapshot_data(ctx.metadata, ctx.repositories, kind, ctx.config.get("github_enabled", False))
        if ctx.humans_only:
            records = records[~records.is_bot.astype(bool)]
        # The collector uses this exact placeholder when an account is missing or deleted.
        records = records[records.author != "Unknown"]
        records = records.assign(author=records.author.str.casefold(), date=records.created_at)
        sources[label] = ActivitySource(records, tuple(item["state"] for item in coverage))
    return sources


def available_logins(sources: dict[str, ActivitySource]) -> list[str]:
    """List observed GitHub accounts, including reviewers without local commits."""
    return sorted({login for source in sources.values() for login in source.records.author.dropna().unique() if login})


def contributor_activity(
    ctx: MetricContext,
    contributor: str | None,
    logins: list[str],
    sources: dict[str, ActivitySource],
    start: date,
    end: date,
) -> pd.DataFrame:
    """Compute counts and observed shares while preserving unlinked and unavailable categories."""
    history = ActivitySource(ctx.commits, tuple(history_coverage(ctx).state))
    commits = ctx.commits
    count = None
    if contributor is not None and history.state != "unavailable":
        selected = commits[commits.contributor == contributor]
        count = selected.loc[calendar_mask(selected.author_date, ctx.timezone, start, end), "sha"].nunique()
    rows = [{"activity": "Commits", "count": count, "coverage": history.state if contributor else "unlinked"}]
    accounts = {login.casefold() for login in logins}
    for label in CATEGORIES[1:]:
        source = sources[label]
        count = None
        if accounts and source.state != "unavailable":
            records = source.records
            matching = records[records.author.isin(accounts) & calendar_mask(records.date, ctx.timezone, start, end)]
            if label == "Code review":
                matching = matching[~matching.pr_author.isin(accounts)]
            count = len(matching.drop_duplicates(["repo", "number"]))
        rows.append({"activity": label, "count": count, "coverage": source.state if accounts else "unlinked"})
    result = pd.DataFrame(rows).astype({"count": "Int64"})
    total = result["count"].sum()
    result["observed_share_pct"] = result["count"].astype("Float64") * 100 / total if total else pd.NA
    return result
