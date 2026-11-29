"""Optional read-only GitHub Actions retained workflow-run observations."""

from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd

from contribution_analytics.github import api_object, api_pages, timestamp
from contribution_analytics.http_client import WorkflowWindowSaturatedError
from contribution_analytics.synchronization import SyncCache


def normalize_run(run: dict) -> dict:
    """Keep the same latest-attempt fields as the full workflow collector."""
    key = run["id"]
    attempt = run.get("run_attempt")
    if type(key) is not int or type(attempt) is not int or attempt < 1:
        raise ValueError("Invalid workflow run")
    return {
        "id": key,
        "workflow_id": run["workflow_id"],
        "status": run["status"],
        "conclusion": run.get("conclusion"),
        "attempt": attempt,
        "created_at": timestamp(run["created_at"], required=True),
        "started_at": timestamp(run.get("run_started_at")),
        "updated_at": timestamp(run.get("updated_at")),
    }


def action_window(identity: str, start: datetime, end: datetime, *, parallel: bool = True) -> list[dict]:
    """Split saturated creation-time windows; fail closed when the one-second cap is reached."""
    start, end = start.replace(microsecond=0), end.replace(microsecond=0)
    bounds = f"{start.isoformat()}..{end.isoformat()}"
    query = urlencode({"per_page": 100, "created": bounds})
    try:
        rows = api_pages(f"repos/{identity}/actions/runs?{query}", jq=".workflow_runs")
        if len(rows) < 1000:
            return rows
    except WorkflowWindowSaturatedError:
        pass  # Split before fetching up to 1000 results that cannot establish completeness.
    seconds = int((end - start).total_seconds())
    if seconds < 2:
        raise ValueError("Saturated workflow creation window")
    mid = start + timedelta(seconds=seconds // 2)
    if parallel:
        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(action_window, identity, start, mid, parallel=False)
            right = pool.submit(action_window, identity, mid, end, parallel=False)
            return left.result() + right.result()
    return action_window(identity, start, mid, parallel=False) + action_window(identity, mid, end, parallel=False)


def incremental_actions(identity: str, previous: dict, now: datetime) -> list[dict]:
    """Replace the recent population and revalidate older unfinished runs individually."""
    # GitHub permits reruns within 30 days of the initial run. Retention/deletion of older
    # completed runs is reconciled periodically, not inferred from a partial response.
    lower = min(now - timedelta(days=31), datetime.fromisoformat(previous["last_at"]) - timedelta(hours=1))
    lower = lower.replace(microsecond=0)
    records = {}
    unfinished = []
    for row in previous["records"]:
        if datetime.fromisoformat(row["created_at"]) >= lower:
            continue
        if row["status"] != "completed":
            unfinished.append(row["id"])
        records[row["id"]] = row

    def refresh_run(run_id):
        """Revalidate an older unfinished run and its identity."""
        row = normalize_run(api_object(f"repos/{identity}/actions/runs/{run_id}"))
        if row["id"] != run_id:
            raise ValueError("Unexpected workflow run identity")
        return row

    if unfinished:
        with ThreadPoolExecutor(max_workers=min(4, len(unfinished))) as pool:
            for row in pool.map(refresh_run, unfinished):
                records[row["id"]] = row
    for run in action_window(identity, lower, now):
        row = normalize_run(run)
        records[row["id"]] = row
    return list(records.values())


ACTION_ERRORS = (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError, subprocess.TimeoutExpired)


def collect_actions(
    snapshot: dict,
    enabled: bool,
    *,
    database: Path | None = None,
    cache_key: str = "",
    auth_scope: str | None = None,
    incremental: bool = False,
    hours: int = 168,
    fresh: bool = False,
    progress=None,
    cache_minutes: int = 0,
) -> dict:
    """Collect retained workflow metadata with bounded-age incremental reconciliation."""
    if not enabled:
        return {"state": "disabled", "reason": "Enable github_actions_enabled and github_enabled."}
    identity = snapshot.get("repository")
    if not identity:
        return {"state": "unavailable", "reason": "GitHub identity or authentication unavailable."}
    cache = SyncCache(
        database, "actions:" + (cache_key or identity), identity, auth_scope, hours, enabled=incremental, fresh=fresh
    )
    recent = cache.recent(cache_minutes)
    if recent is not None:
        # A malformed cached record must not bypass the normal validation/refresh path.
        required = {"id", "workflow_id", "status", "conclusion", "attempt", "created_at", "started_at", "updated_at"}
        if all(required.issubset(row) for row in recent["records"]):
            if progress:
                progress(f"Actions: reused {len(recent['records'])} bounded-age cached records; no API requests")
            return {
                "state": "available",
                "records": recent["records"],
                "fetched_at": recent["last_at"],
                "full_reconciled_at": recent["full_at"],
                "reason": "Reused bounded-age retained workflow runs.",
            }
    previous = cache.previous()
    if previous:
        try:
            records = incremental_actions(identity, previous, cache.now)
        except ACTION_ERRORS:
            previous = None
            if progress:
                progress("Actions incremental refresh failed; reconciling complete retained history.")
    try:
        if previous is None:
            result = {}
            for run in api_pages(f"repos/{identity}/actions/runs?per_page=100", jq=".workflow_runs"):
                row = normalize_run(run)
                result[row["id"]] = row
            records = list(result.values())
        if not cache.save(records, previous) and progress:
            progress("Actions synchronization cache could not be saved.")
        reason = (
            "Incremental retained workflow runs; older completed runs reconciled periodically."
            if previous
            else "Retained workflow runs; only latest attempt metadata."
        )
        if progress:
            progress(f"Actions: {len(records)} records; {'incremental' if previous else 'full'} reconciliation")
        return {
            "state": "available",
            "records": records,
            "fetched_at": cache.now.isoformat(),
            "full_reconciled_at": previous["full_at"] if previous else cache.now.isoformat(),
            "reason": reason,
        }
    except ACTION_ERRORS:
        return {"state": "unavailable", "reason": "Actions collection failed; check permissions and API limits."}


def action_metrics(ctx) -> pd.DataFrame:
    """Summarize latest run conclusions, rerun frequency and observed elapsed times."""
    rows = []
    for item in ctx.metadata:
        if item["name"] not in ctx.repositories:
            continue
        entry = item.get("actions", {})
        if entry.get("state") != "available":
            continue
        records = [
            row
            for row in entry["records"]
            if ctx.start <= pd.Timestamp(row["created_at"]).tz_convert(ctx.timezone).date() <= ctx.end
        ]
        groups = {}
        for record in records:
            groups.setdefault(record["workflow_id"], []).append(record)
        for workflow, group in groups.items():
            complete = [r for r in group if r["status"] == "completed"]
            relevant = [r for r in complete if r["conclusion"] in {"success", "failure", "timed_out"}]
            successful = sum(r["conclusion"] == "success" for r in relevant)
            failed = len(relevant) - successful
            frame = pd.DataFrame(group)
            first = pd.to_datetime(frame.created_at, utc=True)
            start = pd.to_datetime(frame.started_at, utc=True)
            end = pd.to_datetime(frame.updated_at, utc=True)
            # Latest start on reruns is not the original queue time.
            queue = ((start - first).dt.total_seconds() / 60)[frame.attempt == 1]
            elapsed = ((end - start).dt.total_seconds() / 60)[frame.status == "completed"]
            queue, elapsed = queue[queue >= 0], elapsed[elapsed >= 0]
            rows.append(
                {
                    "repo": item["name"],
                    "workflow_id": workflow,
                    "runs": len(group),
                    "completed": len(complete),
                    "success_failure_timeout_n": len(relevant),
                    "success_pct": 100 * successful / len(relevant) if relevant else None,
                    "failure_timeout_pct": 100 * failed / len(relevant) if relevant else None,
                    "rerun_pct": 100 * (frame.attempt > 1).sum() / len(frame),
                    "queue_median_minutes_first_attempt": queue.median(),
                    "latest_attempt_elapsed_median_minutes_proxy": elapsed.median(),
                    "latest_attempt_elapsed_p95_minutes_proxy": elapsed.quantile(0.95),
                }
            )
    return pd.DataFrame(rows)
