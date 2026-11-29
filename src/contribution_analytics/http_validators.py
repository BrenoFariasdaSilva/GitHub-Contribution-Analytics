"""Persist only metric-relevant REST response fields and their HTTP validators."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from contribution_analytics.disk_cache import fingerprint
from contribution_analytics.sqlite_cache import SQLiteCache

RUN_FIELDS = ("id", "workflow_id", "status", "conclusion", "run_attempt", "created_at", "run_started_at", "updated_at")
LIFECYCLE_FIELDS = ("id", "number", "state", "created_at", "closed_at", "merged_at", "updated_at")


def select(row: dict, fields: tuple[str, ...]) -> dict:
    """Keep only fields consumed by current metrics, retaining missing-field semantics."""
    return {key: row[key] for key in fields if key in row}


def project_row(row: dict, kind: str) -> dict:
    """Strip titles, bodies, comments, and unrelated private API metadata before storage."""
    if not isinstance(row, dict):
        raise ValueError("Invalid REST record")
    if kind in {"issues", "pulls"}:
        result = select(row, LIFECYCLE_FIELDS)
        if "pull_request" in row:
            result["pull_request"] = {}
        if "user" in row:
            result["user"] = select(row["user"], ("login", "type")) if row["user"] is not None else None
        if "labels" in row:
            labels = row["labels"]
            if isinstance(labels, list) and all(isinstance(label, dict) and isinstance(label.get("name"), str)
                                                for label in labels):
                result["labels"] = [{"name": "bug"} for label in labels if label["name"].casefold() == "bug"]
        return result
    if kind == "reviews":
        result = select(row, ("id", "submitted_at", "state"))
        if "user" in row:
            result["user"] = select(row["user"], ("login",)) if row["user"] is not None else None
        return result
    if kind == "detail":
        return select(row, ("additions", "deletions", "merge_commit_sha"))
    if kind == "releases":
        return select(row, ("id", "tag_name", "published_at", "draft"))
    if kind == "runs":
        return select(row, RUN_FIELDS)
    raise ValueError("Unsupported REST response projection")


def projection(url: str, payload):
    """Return None for unsupported endpoints rather than persisting arbitrary responses."""
    path = urlsplit(url).path
    match = re.fullmatch(
        r"/(?:repos/[^/]+/[^/]+|repositories/\d+)/(issues|pulls|releases|pulls/\d+|"
        r"pulls/\d+/reviews|actions/runs(?:/\d+)?)", path)
    if not match:
        return None
    suffix = match[1]
    if suffix == "actions/runs":
        result = {"workflow_runs": [project_row(row, "runs") for row in payload["workflow_runs"]]}
        if type(payload.get("total_count")) is int:
            result["total_count"] = payload["total_count"]
        return result
    if suffix.startswith("actions/runs/"):
        return project_row(payload, "runs")
    if suffix.endswith("/reviews"):
        kind = "reviews"
    elif suffix.startswith("pulls/"):
        return project_row(payload, "detail")
    else:
        kind = suffix
    if not isinstance(payload, list):
        raise ValueError("Expected projected REST list")
    return [project_row(row, kind) for row in payload]


def validator_store(path, auth_scope: str, url: str) -> SQLiteCache:
    """Bind each response to its exact URL, account/token identity and projection version."""
    key = fingerprint([auth_scope, url])
    return SQLiteCache(path, "http:" + key, fingerprint(["http-projection-v2", key]))
