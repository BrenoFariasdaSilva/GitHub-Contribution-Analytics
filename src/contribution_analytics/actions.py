"""Optional read-only GitHub Actions retained workflow-run observations."""
from __future__ import annotations

import subprocess
from datetime import datetime, timezone

import pandas as pd

from contribution_analytics.github import api_pages, timestamp


def collect_actions(snapshot: dict, enabled: bool) -> dict:
    """Collect retained run metadata via pagination, without logs, secrets or job payloads."""
    if not enabled:
        return {"state": "disabled", "reason": "Enable github_actions_enabled and github_enabled."}
    identity = snapshot.get("repository")
    if not identity:
        return {"state": "unavailable", "reason": "GitHub identity or authentication unavailable."}
    try:
        result = {}
        for run in api_pages(f"repos/{identity}/actions/runs?per_page=100", jq=".workflow_runs"):
            key = run["id"]
            attempt = run.get("run_attempt")
            if type(key) is not int or type(attempt) is not int or attempt < 1:
                raise ValueError("Invalid workflow run")
            result[key] = {"id": key, "workflow_id": run["workflow_id"], "status": run["status"],
                           "conclusion": run.get("conclusion"), "attempt": attempt,
                           "created_at": timestamp(run["created_at"], required=True),
                           "started_at": timestamp(run.get("run_started_at")),
                           "updated_at": timestamp(run.get("updated_at"))}
        return {"state": "available", "records": list(result.values()),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "reason": "Retained workflow runs; only latest attempt metadata."}
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError, subprocess.TimeoutExpired):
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
        records = [row for row in entry["records"] if ctx.start <=
                   pd.Timestamp(row["created_at"]).tz_convert(ctx.timezone).date() <= ctx.end]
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
            rows.append({"repo": item["name"], "workflow_id": workflow, "runs": len(group),
                         "completed": len(complete), "success_failure_timeout_n": len(relevant),
                         "success_pct": 100 * successful / len(relevant) if relevant else None,
                         "failure_timeout_pct": 100 * failed / len(relevant) if relevant else None,
                         "rerun_pct": 100 * (frame.attempt > 1).sum() / len(frame),
                         "queue_median_minutes_first_attempt": queue.median(),
                         "latest_attempt_elapsed_median_minutes_proxy": elapsed.median(),
                         "latest_attempt_elapsed_p95_minutes_proxy": elapsed.quantile(.95)})
    return pd.DataFrame(rows)
