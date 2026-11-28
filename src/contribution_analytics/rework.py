"""Opt-in first-parent line provenance; no source contents are persisted."""
from __future__ import annotations

import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from contribution_analytics.git import default_ref, excluded, run_git

VERSION = 1
EVENT_COLUMNS = ["repo", "sha", "at", "origin", "origin_at", "path", "lines"]
COHORT_COLUMNS = ["repo", "sha", "at", "lines"]


def blob_lines(repo: Path, oid: str, mode: str) -> list[bytes]:
    """Read UTF-8 regular text blobs only; preserve newline boundaries and exact content."""
    if not mode.startswith("100"):
        return []
    raw = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", oid], capture_output=True, check=True).stdout
    if b"\0" in raw:
        return []
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return []
    return raw.splitlines(keepends=True)


def changed_blobs(repo: Path, sha: str, parent: str | None):
    """Yield raw mode/OID pairs and rename paths for the first-parent tree transition."""
    args = ["diff-tree", "--no-commit-id", "--raw", "-r", "-z", "-M", "--no-abbrev"]
    raw = run_git(repo, *args, parent, sha) if parent else run_git(repo, *args, "--root", sha)
    tokens = iter(raw.split("\0"))
    for header in tokens:
        if not header:
            continue
        old_mode, new_mode, old_oid, new_oid, status = header.removeprefix(":").split()
        old_path = next(tokens)
        new_path = next(tokens) if status.startswith("R") else old_path
        yield old_mode, new_mode, old_oid, new_oid, old_path, new_path


def collect_rework(repo: Path, config: dict, cache: Path) -> dict:
    """Incrementally replay first-parent text transitions; rebuild after history/config changes."""
    if not config.get("rework_enabled", False):
        return {"state": "disabled", "reason": "Enable rework_enabled and refresh analysis."}
    if run_git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
        return {"state": "unavailable", "reason": "Shallow history cannot establish line provenance."}
    try:
        ref = default_ref(repo)
        history = [line.split(" ", 1) for line in run_git(
            repo, "log", "--first-parent", "--reverse", "--format=%H %ct", ref).splitlines()]
        fingerprint = hashlib.sha256(json.dumps([VERSION, str(repo.resolve()), sorted(config["exclude_dirs"]),
                                                sorted(config["exclude_files"])], sort_keys=True).encode()).hexdigest()
        state = {"fingerprint": fingerprint, "head": None, "paths": {}, "dates": {}, "cohorts": [], "events": []}
        try:
            previous = json.loads(cache.read_text(encoding="utf-8"))
            if previous["fingerprint"] == fingerprint and previous["head"] in {h[0] for h in history}:
                state = previous
        except (OSError, ValueError, KeyError):
            pass
        parent = state["head"]
        offset = next((i + 1 for i, h in enumerate(history) if h[0] == parent), 0)
        for sha, stamp in history[offset:]:
            stamp = int(stamp)
            if parent and stamp < state["dates"][parent]:
                raise ValueError("Nonmonotonic first-parent committer timestamps")
            state["dates"][sha] = stamp
            added = 0
            for om, nm, oo, no, old_path, new_path in changed_blobs(repo, sha, parent):
                before = [] if excluded(old_path, config) else blob_lines(repo, oo, om)
                after = [] if excluded(new_path, config) else blob_lines(repo, no, nm)
                origins = state["paths"].pop(old_path, [])
                if len(before) != len(origins):
                    raise ValueError("Line provenance does not match parent blob")
                new_origins = []
                removed = Counter()
                for tag, i, j, k, last in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
                    if tag == "equal":
                        new_origins.extend(origins[i:j])
                    else:
                        removed.update(origins[i:j])
                        new_origins.extend([sha] * (last - k))
                        added += last - k
                if after:
                    state["paths"][new_path] = new_origins
                for origin, count in removed.items():
                    state["events"].append({"sha": sha, "at": stamp, "origin": origin,
                                            "origin_at": state["dates"][origin], "path": old_path, "lines": count})
            if added:
                state["cohorts"].append({"sha": sha, "at": stamp, "lines": added})
            parent = sha
            state["head"] = sha
        observed = int(datetime.now(timezone.utc).timestamp())
        if history and int(history[-1][1]) > observed:
            raise ValueError("Future-dated first-parent history")
        cache.parent.mkdir(parents=True, exist_ok=True)
        temp = cache.with_suffix(".tmp")
        temp.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
        temp.replace(cache)
        return {"state": "available", "ref": ref, "head": parent, "observed_at": observed,
                "cohorts": state["cohorts"], "events": state["events"]}
    except (RuntimeError, ValueError, KeyError, OSError, subprocess.SubprocessError):
        return {"state": "unavailable", "reason": "First-parent provenance could not be established."}


def provenance_data(metadata: list, repositories: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Collect scoped provenance and coverage without treating disabled or failed data as zero."""
    by_name = {item["name"]: item.get("rework", {}) for item in metadata}
    events, cohorts, coverage = [], [], []
    for name in repositories:
        entry = by_name.get(name, {})
        coverage.append({"repo": name, "state": entry.get("state", "unavailable"), "ref": entry.get("ref"),
                         "observed_at": entry.get("observed_at"), "reason": entry.get("reason", "")})
        if entry.get("state") == "available":
            events.extend({"repo": name, **row} for row in entry["events"])
            cohorts.extend({"repo": name, **row} for row in entry["cohorts"])
    return (pd.DataFrame(events, columns=EVENT_COLUMNS), pd.DataFrame(cohorts, columns=COHORT_COLUMNS),
            pd.DataFrame(coverage))


def epoch_bounds(start, end, tz: str) -> tuple[int, int]:
    """Return inclusive lower and exclusive upper local date bounds as UTC epoch seconds."""
    lower = pd.Timestamp(start).tz_localize(tz)
    upper = (pd.Timestamp(end) + pd.Timedelta(days=1)).tz_localize(tz)
    return int(lower.timestamp()), int(upper.timestamp())


def recent_rework(events: pd.DataFrame, coverage: pd.DataFrame, start, end, tz: str, window: int) -> pd.DataFrame:
    """Measure recently introduced deletions among all deletions in the observed period."""
    lower, upper = epoch_bounds(start, end, tz)
    rows = []
    for item in coverage.to_dict("records"):
        if item["state"] != "available":
            rows.append({"repo": item["repo"], "deleted_lines": None, "recent_deleted_lines": None,
                         "recent_rework_pct": None})
            continue
        data = events[(events.repo == item["repo"]) & (events["at"] >= lower) & (events["at"] < upper)]
        total = int(data.lines.sum())
        recent = int(data[(data["at"] - data.origin_at) <= window * 86400].lines.sum())
        rows.append({"repo": item["repo"], "deleted_lines": total, "recent_deleted_lines": recent,
                     "recent_rework_pct": recent / total * 100 if total else None})
    return pd.DataFrame(rows)
