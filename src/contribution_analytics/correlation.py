"""Optional GitHub enrichment and descriptive PR/rework associations."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from contribution_analytics.github import api_object, api_pages, graphql, timestamp, valid_repository
from contribution_analytics.pr_cache import PullCache
from contribution_analytics.rework import epoch_bounds

PR_COLUMNS = [
    "repo",
    "number",
    "merge_sha",
    "created_at",
    "merged_at",
    "additions",
    "deletions",
    "first_review_hours",
    "review_span_hours",
    "change_requests",
    "review_state",
    "detail_collected_at",
]


API_ERRORS = (RuntimeError, ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.TimeoutExpired)


def pr_row(pr: dict) -> dict:
    """Create the same unavailable-by-default measurement for either transport."""
    return {
        "number": pr["number"],
        "created_at": pr["created_at"],
        "merged_at": pr["merged_at"],
        "merge_sha": None,
        "additions": None,
        "deletions": None,
        "first_review_hours": None,
        "review_span_hours": None,
        "change_requests": None,
        "review_state": "unavailable",
    }


def apply_detail(row: dict, detail: dict) -> None:
    """Validate PR size before publishing any size measurement."""
    add, delete = detail["additions"], detail["deletions"]
    if type(add) is not int or type(delete) is not int or min(add, delete) < 0:
        raise ValueError("Invalid PR size")
    row.update(merge_sha=detail.get("merge_commit_sha"), additions=add, deletions=delete)


def apply_reviews(row: dict, reviews: list[dict]) -> None:
    """Calculate identical submitted-review metrics for either API representation."""
    by_id = {r["id"]: r for r in reviews if r.get("submitted_at") and r.get("state") != "PENDING"}
    merged = pd.Timestamp(row["merged_at"])
    created = pd.Timestamp(row["created_at"])
    submitted = [(pd.Timestamp(timestamp(r["submitted_at"], required=True)), r["state"]) for r in by_id.values()]
    submitted = [(t, s) for t, s in submitted if created <= t <= merged]
    times = sorted(t for t, _ in submitted)
    approved = sorted(t for t, status in submitted if status == "APPROVED")
    reviewers = {
        r.get("user", {}).get("login")
        for r in by_id.values()
        if r.get("user") and created <= pd.Timestamp(r["submitted_at"]) <= merged
    }
    row["reviewer_count"] = len([r for r in reviewers if isinstance(r, str) and r])
    row["reviewer_logins"] = sorted(r for r in reviewers if isinstance(r, str) and r)
    if approved:
        row["first_approval_hours"] = (approved[0] - created).total_seconds() / 3600
        row["last_approval_to_merge"] = (merged - approved[-1]).total_seconds() / 3600
    row.update(review_state="available", change_requests=sum(s == "CHANGES_REQUESTED" for _, s in submitted))
    if times:
        row.update(
            first_review_hours=(times[0] - created).total_seconds() / 3600,
            review_span_hours=(times[-1] - times[0]).total_seconds() / 3600,
        )


def collect_pr(identity: str, pr: dict, request_pool=None) -> dict:
    """Fetch a merged PR and its complete review pages without changing metric semantics."""
    number = pr["number"]
    row = pr_row(pr)
    detail_url = f"repos/{identity}/pulls/{number}"
    review_url = f"repos/{identity}/pulls/{number}/reviews?per_page=100"
    detail_job = request_pool.submit(api_object, detail_url) if request_pool else None
    review_job = request_pool.submit(api_pages, review_url) if request_pool else None
    try:
        apply_detail(row, detail_job.result() if detail_job else api_object(detail_url))
    except API_ERRORS:
        pass
    try:
        apply_reviews(row, review_job.result() if review_job else api_pages(review_url))
    except API_ERRORS:
        pass
    row["detail_collected_at"] = datetime.now(timezone.utc).isoformat()
    return row


def collect_batch(identity: str, pending: list[tuple[int, dict]]) -> dict[int, dict]:
    """Batch PR details and first review page; incomplete nodes are retried via REST."""
    if not valid_repository(identity):
        return {}
    owner, name = identity.split("/")
    fields = (
        "number createdAt mergedAt updatedAt additions deletions mergeCommit { oid } "
        "reviews(first: 100) { totalCount pageInfo { hasNextPage } "
        "nodes { id submittedAt state author { login } } }"
    )
    if any(type(pr["number"]) is not int or pr["number"] <= 0 for _, pr in pending):
        return {}
    aliases = " ".join(f"p{index}: pullRequest(number: {pr['number']}) {{ {fields} }}" for index, pr in pending)
    query = f"query Analytics {{ repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{ {aliases} }} }}"
    try:
        data = graphql(query)["repository"]
    except API_ERRORS:
        return {}
    results = {}
    for index, pr in pending:
        try:
            node = data[f"p{index}"]
            if node["number"] != pr["number"] or any(
                timestamp(node[field], required=True) != timestamp(pr[key], required=True)
                for field, key in (("createdAt", "created_at"), ("mergedAt", "merged_at"), ("updatedAt", "updated_at"))
            ):
                continue
            reviews = node["reviews"]
            nodes = reviews["nodes"]
            if reviews["pageInfo"]["hasNextPage"] or len(nodes) != reviews["totalCount"]:
                continue  # REST retrieves every review page, not a truncated sample.
            merge_sha = (node.get("mergeCommit") or {}).get("oid")
            if not isinstance(merge_sha, str) or not merge_sha:
                continue  # REST remains authoritative when the GraphQL commit is inaccessible.
            row = pr_row(pr)
            apply_detail(
                row, {"additions": node["additions"], "deletions": node["deletions"], "merge_commit_sha": merge_sha}
            )
            apply_reviews(
                row,
                [
                    {
                        "id": review["id"],
                        "submitted_at": review["submittedAt"],
                        "state": review["state"],
                        "user": review["author"],
                    }
                    for review in nodes
                ],
            )
            row["detail_collected_at"] = datetime.now(timezone.utc).isoformat()
            results[index] = row
        except API_ERRORS:
            continue
    return results


def enrich_github(
    snapshot: dict,
    enabled: bool,
    *,
    workers: int = 1,
    progress: Callable[[str], None] | None = None,
    cache: Path | None = None,
    cache_hours: int = 0,
    auth_scope: str | None = None,
    fresh: bool = False,
    database: Path | None = None,
    batch_size: int = 0,
) -> dict:
    """Collect optional PR details/reviews, issue labels and published releases independently."""
    if not enabled:
        return {"state": "disabled", "pulls": [], "bugs": [], "releases": [], "coverage": []}
    identity = snapshot.get("repository")
    if not identity:
        return {"state": "unavailable", "pulls": [], "bugs": [], "releases": [], "coverage": []}
    data = {"state": "available", "pulls": [], "bugs": [], "releases": [], "coverage": []}
    merged_prs = [pr for pr in snapshot["pulls"]["records"] if pr["state"] == "merged"]
    expected = len(merged_prs)
    pr_cache = PullCache(cache, identity, auth_scope, cache_hours, fresh=fresh, database=database)
    now = datetime.now(timezone.utc)
    results = {}
    pending = []
    for index, pr in enumerate(merged_prs):
        if snapshot["pulls"]["state"] == "available" and (cached := pr_cache.get(pr, now)) is not None:
            results[index] = cached
        else:
            pending.append((index, pr))
    hits = len(results)
    if progress:
        progress(f"{expected} merged PRs; {hits} cached, {len(pending)} to fetch ({workers} worker(s))")
    if progress and pr_cache.misses:
        progress(
            "PR cache misses: " + ", ".join(f"{reason}={count}" for reason, count in sorted(pr_cache.misses.items()))
        )
    if batch_size and pending:
        offset, size, failures = 0, batch_size, 0
        while offset < len(pending) and failures < 4:
            batch = pending[offset : offset + size]
            collected = collect_batch(identity, batch)
            if not collected:
                failures += 1
                if size > 1:
                    size = max(1, size // 2)
                    continue  # Retry the same range at lower query cost.
            else:
                failures = 0
            offset += len(batch)
            if len(collected) < len(batch):
                size = max(1, size // 2)
            elif size < batch_size:
                size = min(batch_size, size + 1)
            for index, pr in batch:
                if index in collected:
                    results[index] = collected[index]
                    pr_cache.put(pr, collected[index])
            if not pr_cache.checkpoint() and progress:
                progress("PR batch checkpoint failed; continuing collection.")
            if progress:
                progress(f"GraphQL batch: {len(collected)}/{len(batch)} complete; remaining use REST")
        pending = [(index, pr) for index, pr in pending if index not in results]
        if pending and progress:
            progress(f"GraphQL: {len(pending)} PRs require complete REST fallback")
    completed_before_rest = len(results)
    if workers == 1:
        for completed, (index, pr) in enumerate(pending, 1):
            results[index] = collect_pr(identity, pr)
            pr_cache.put(pr, results[index])
            if completed % 10 == 0 and not pr_cache.checkpoint() and progress:
                progress("PR cache checkpoint failed; continuing collection.")
            if progress and (completed == 1 or completed % 10 == 0 or completed == len(pending)):
                progress(f"deep GitHub: completed {completed_before_rest + completed}/{expected} merged PRs")
    elif pending:
        # Preserve snapshot order regardless of completion order; at most workers active API calls.
        with ThreadPoolExecutor(max_workers=workers) as requests, ThreadPoolExecutor(max_workers=workers) as pool:
            jobs = {pool.submit(collect_pr, identity, pr, requests): (index, pr) for index, pr in pending}
            for completed, job in enumerate(as_completed(jobs), 1):
                index, pr = jobs[job]
                results[index] = job.result()
                pr_cache.put(pr, results[index])
                if completed % 10 == 0 and not pr_cache.checkpoint() and progress:
                    progress("PR cache checkpoint failed; continuing collection.")
                if progress and (completed == 1 or completed % 10 == 0 or completed == len(pending)):
                    progress(f"deep GitHub: completed {completed_before_rest + completed}/{expected} merged PRs")
    data["pulls"] = [results[index] for index in range(expected)]
    if snapshot["pulls"]["state"] == "available" and not pr_cache.save() and progress:
        progress("PR cache could not be saved; results still collected.")
    for field, count in [
        ("PR details", sum(r["additions"] is not None for r in data["pulls"])),
        ("PR reviews", sum(r["review_state"] == "available" for r in data["pulls"])),
    ]:
        state = (
            "unavailable"
            if snapshot["pulls"]["state"] != "available"
            else ("available" if count == expected else "partial" if count else "unavailable")
        )
        data["coverage"].append(
            {
                "source": field,
                "state": state,
                "available": count,
                "expected": expected,
                "cached": hits,
                "max_cache_hours": cache_hours,
                "oldest_observation": min((r["detail_collected_at"] for r in data["pulls"]), default=None),
            }
        )
    issues = snapshot.get("issues", {})
    if issues.get("state") == "available" and all(
        type(row.get("bug_label")) is bool for row in issues.get("records", [])
    ):
        data["bugs"] = [
            {"number": row["number"], "created_at": row["created_at"]} for row in issues["records"] if row["bug_label"]
        ]
        data["coverage"].append(
            {
                "source": "bugs",
                "state": "available",
                "reason": issues.get("reason"),
                "full_reconciled_at": issues.get("full_reconciled_at"),
            }
        )
        if progress:
            progress("deep GitHub: reused issue snapshot for bug labels")
        sources = ("releases",)
    else:
        sources = ("bugs", "releases")
    for source in sources:
        if progress:
            progress(f"deep GitHub: fetching {source}")
        try:
            if source == "bugs":
                rows = api_pages(f"repos/{identity}/issues?state=all&labels=bug&per_page=100")
                data[source] = list(
                    {
                        r["number"]: {"number": r["number"], "created_at": timestamp(r["created_at"], required=True)}
                        for r in rows
                        if "pull_request" not in r
                    }.values()
                )
            else:
                rows = api_pages(f"repos/{identity}/releases?per_page=100")
                data[source] = list(
                    {
                        r["id"]: {"tag": r["tag_name"], "published_at": timestamp(r["published_at"], required=True)}
                        for r in rows
                        if not r.get("draft") and r.get("published_at")
                    }.values()
                )
            data["coverage"].append({"source": source, "state": "available"})
        except API_ERRORS:
            data["coverage"].append({"source": source, "state": "unavailable"})
    collected = sum(r.get("review_state") == "available" and "reviewer_logins" in r for r in data["pulls"])
    data["review_identity"] = {
        "state": "unavailable"
        if snapshot["pulls"]["state"] != "available"
        else ("available" if collected == expected else "partial" if collected else "unavailable"),
        "reason": f"Reviewer identity collected for {collected}/{expected} merged PRs.",
    }
    data["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return data


def pr_correlations(
    metadata: list,
    repos: list[str],
    events: pd.DataFrame,
    cohorts: pd.DataFrame,
    provenance: pd.DataFrame,
    commits: pd.DataFrame,
    start,
    end,
    tz: str,
    days: int = 21,
):
    """Join exact merge SHA to first-parent cohorts; missing associations and censored windows stay null."""
    lower, upper = epoch_bounds(start, end, tz)
    by_name = {item["name"]: item.get("github_deep", {}) for item in metadata}
    repo_meta = {item["name"]: item for item in metadata}
    rows, coverage, bugs, releases = [], [], [], []
    # Each merge uses the same first-parent cohort/removal population. Index it once
    # instead of scanning potentially large provenance tables for every pull request.
    introduced_by_sha = {
        (name, sha): (int(group["at"].iloc[0]), int(group.lines.sum()))
        for (name, sha), group in cohorts.groupby(["repo", "sha"], sort=False)
    }
    eligible_removals = events[events["at"] - events.origin_at <= days * 86400]
    removed_by_sha = eligible_removals.groupby(["repo", "origin"], sort=False).lines.sum().to_dict()
    upper_timestamp = pd.Timestamp(upper, unit="s", tz="UTC")
    for name in repos:
        entry = by_name.get(name, {})
        coverage.extend(
            {"repo": name, **r}
            for r in entry.get("coverage", [])
            or [{"source": "GitHub enrichment", "state": entry.get("state", "unavailable")}]
        )
        repo_commits = commits[commits.repo == name]
        known_shas = set(repo_commits.sha)
        reverted_at = {}
        if "reverts_sha" in repo_commits and not repo_commits.empty:
            times = pd.to_datetime(repo_commits.committer_date, utc=True)
            valid_reverts = repo_commits.reverts_sha.notna() & (times < upper_timestamp)
            reverted_at = times[valid_reverts].groupby(repo_commits.reverts_sha[valid_reverts]).max().to_dict()
        observed = provenance[(provenance.repo == name) & (provenance.state == "available")]
        cutoff = min(upper - 1, int(observed.observed_at.iloc[0])) if not observed.empty else 0
        for r in entry.get("pulls", []):
            merged = int(pd.Timestamp(r["merged_at"]).timestamp())
            if not lower <= merged < upper:
                continue
            row = {
                "repo": name,
                **{k: v for k, v in r.items() if k != "reviewer_logins"},
                "pr_churn": None,
                "introduced_lines": None,
                "rework_pct": None,
                "explicit_revert_observed": None,
            }
            if r["additions"] is not None:
                row["pr_churn"] = r["additions"] + r["deletions"]
            sha = r["merge_sha"]
            introduced = introduced_by_sha.get((name, sha))
            if introduced is not None and introduced[0] + days * 86400 <= cutoff:
                count = introduced[1]
                removed = int(removed_by_sha.get((name, sha), 0))
                row.update(introduced_lines=count, rework_pct=removed / count * 100 if count else None)
            if sha and "reverts_sha" in repo_commits and sha in known_shas:
                row["explicit_revert_observed"] = bool(reverted_at.get(sha, pd.NaT) >= pd.Timestamp(r["merged_at"]))
            rows.append(row)
        states = {r["source"]: r["state"] for r in entry.get("coverage", [])}
        bugs.append(
            {
                "repo": name,
                "bug_issues_opened": sum(
                    lower <= pd.Timestamp(r["created_at"]).timestamp() < upper for r in entry.get("bugs", [])
                )
                if states.get("bugs") == "available"
                else None,
            }
        )
        for r in entry.get("releases", []):
            published = pd.Timestamp(r["published_at"])
            if not lower <= published.timestamp() < upper:
                continue
            times = pd.to_datetime(repo_commits.author_date, utc=True)
            until = published + pd.Timedelta(days=30)
            source = repo_meta[name]
            collected = source.get("analyzed_at")
            complete = (
                until.timestamp() <= upper
                and collected is not None
                and until <= pd.Timestamp(collected)
                and not source.get("is_shallow")
                and not str(source.get("cache_status", "")).startswith("stale")
            )
            fixes = repo_commits[
                (repo_commits.commit_type == "fix")
                & ~repo_commits.is_merge.astype(bool)
                & (times >= published)
                & (times < until)
            ]
            releases.append({"repo": name, **r, "fix_commits_30d": int(fixes.sha.nunique()) if complete else None})
    columns = PR_COLUMNS + ["pr_churn", "introduced_lines", "rework_pct", "explicit_revert_observed"]
    return pd.DataFrame(rows, columns=columns), pd.DataFrame(coverage), pd.DataFrame(bugs), pd.DataFrame(releases)


def spearman_size_rework(prs: pd.DataFrame) -> dict:
    """Report pairwise rank correlation only with at least three nonconstant matched PRs."""
    pairs = prs[["pr_churn", "rework_pct"]].dropna()
    valid = len(pairs) >= 3 and all(pairs[c].nunique() > 1 for c in pairs)
    return {"matched_prs": len(pairs), "spearman_rho": float(pairs.rank().corr().iloc[0, 1]) if valid else None}
