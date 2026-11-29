"""Opt-in first-parent line provenance; no source contents are persisted."""

# Security boundary: Git is a trusted PATH dependency; blob IDs originate from Git tree objects.

from __future__ import annotations

import hashlib
import json
import subprocess
from collections import Counter
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from contribution_analytics.blob_reader import BlobReader, text_lines
from contribution_analytics.disk_cache import write_json
from contribution_analytics.file_classification import classification_signature
from contribution_analytics.git import default_ref, excluded, run_git
from contribution_analytics.history_cache import git_policy

VERSION = 2
EVENT_COLUMNS = ["repo", "sha", "at", "origin", "origin_at", "path", "lines"]
COHORT_COLUMNS = ["repo", "sha", "at", "lines"]


def blob_lines(repo: Path, oid: str, mode: str) -> list[bytes]:
    """Read UTF-8 regular text blobs only; preserve newline boundaries and exact content."""
    if not mode.startswith("100"):
        return []
    raw = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", oid], capture_output=True, check=True).stdout  # noqa: S603, S607
    return text_lines(raw)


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


def batch_changes(repo: Path, shas: list[str], parent: str | None) -> dict:
    """Read first-parent tree transitions in one bounded Git process, including merges and root commits."""
    lines = []
    for sha in shas:
        lines.append(f"{sha} {parent}" if parent else sha)
        parent = sha
    raw = run_git(
        repo,
        "diff-tree",
        "--stdin",
        "--root",
        "--raw",
        "-r",
        "-z",
        "-M",
        "--no-abbrev",
        input_text="\n".join(lines) + "\n",
    )
    changes = {sha: [] for sha in shas}
    tokens = iter(raw.split("\0"))
    current = None
    for token in tokens:
        if not token:
            continue
        if token in changes:
            current = token
            continue
        if current is None or not token.startswith(":"):
            raise ValueError("Unexpected batched Git diff-tree output")
        old_mode, new_mode, old_oid, new_oid, status = token[1:].split()
        old_path = next(tokens)
        new_path = next(tokens) if status.startswith("R") else old_path
        changes[current].append((old_mode, new_mode, old_oid, new_oid, old_path, new_path))
    return changes


def transitions(repo: Path, history: list, parent: str | None, batch_size: int = 32):
    """Yield exact ordered transitions, falling back to individual diffs if batching is unsupported."""
    for start in range(0, len(history), batch_size):
        batch = history[start : start + batch_size]
        try:
            changes = batch_changes(repo, [sha for sha, _ in batch], parent)
        except (RuntimeError, ValueError, StopIteration, OSError):
            changes = None
        for sha, stamp in batch:
            yield sha, stamp, changes[sha] if changes is not None else changed_blobs(repo, sha, parent)
            parent = sha


def collect_rework(
    repo: Path,
    config: dict,
    cache: Path,
    *,
    progress: Callable[[str], None] | None = None,
    fresh: bool = False,
    reader: BlobReader | None = None,
) -> dict:
    """Incrementally replay first-parent text transitions; rebuild after history/config changes."""
    if not config.get("rework_enabled", False):
        return {"state": "disabled", "reason": "Enable rework_enabled and refresh analysis."}
    try:
        if run_git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
            return {"state": "unavailable", "reason": "Shallow history cannot establish line provenance."}
        ref = default_ref(repo)
        history = [
            line.split(" ", 1)
            for line in run_git(repo, "log", "--first-parent", "--reverse", "--format=%H %ct", ref).splitlines()
        ]
        fingerprint = hashlib.sha256(
            json.dumps(
                [
                    VERSION,
                    str(repo.resolve()),
                    sorted(config["exclude_dirs"]),
                    sorted(config["exclude_files"]),
                    classification_signature(config),
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()
        state = {
            "fingerprint": fingerprint,
            "head": None,
            "paths": {},
            "dates": {},
            "cohorts": [],
            "events": [],
            "sizes": [],
        }
        policy = git_policy(repo, run_git)
        if not fresh and policy:
            try:
                previous = json.loads(cache.read_text(encoding="utf-8"))
                prefix = next((i + 1 for i, h in enumerate(history) if h[0] == previous["head"]), 0)
                expected_dates = {sha: int(stamp) for sha, stamp in history[:prefix]}
                if (
                    prefix
                    and previous["fingerprint"] == fingerprint
                    and previous["dates"] == expected_dates
                    and previous.get("git_policy", policy) == policy
                    and all(key in previous for key in ("paths", "cohorts", "events", "sizes"))
                ):
                    state = previous
            except (OSError, ValueError, KeyError, TypeError):
                pass
        parent = state["head"]
        offset = next((i + 1 for i, h in enumerate(history) if h[0] == parent), 0)
        if progress:
            progress(f"{offset}/{len(history)} first-parent commits cached; {len(history) - offset} to replay")
        with nullcontext(reader) if reader is not None else BlobReader(repo) as reader:
            for index, (sha, stamp, changes) in enumerate(transitions(repo, history[offset:], parent), offset + 1):
                if progress and (index == offset + 1 or index % 25 == 0):
                    progress(f"first-parent commit {index}/{len(history)} ({sha[:12]})")
                stamp = int(stamp)
                if parent and stamp < state["dates"][parent]:
                    raise ValueError("Nonmonotonic first-parent committer timestamps")
                state["dates"][sha] = stamp
                added = 0
                for om, nm, oo, no, old_path, new_path in changes:
                    before = [] if excluded(old_path, config) else reader.lines(oo, om)
                    after = [] if excluded(new_path, config) else reader.lines(no, nm)
                    origins = state["paths"].pop(old_path, [])
                    if len(before) != len(origins):
                        raise ValueError("Line provenance does not match parent blob")
                    new_origins = []
                    removed = Counter()
                    opcodes = (
                        [("equal", 0, len(before), 0, len(after))]
                        if before == after
                        else (SequenceMatcher(None, before, after, autojunk=False).get_opcodes())
                    )
                    for tag, i, j, k, last in opcodes:
                        if tag == "equal":
                            new_origins.extend(origins[i:j])
                        else:
                            removed.update(origins[i:j])
                            new_origins.extend([sha] * (last - k))
                            added += last - k
                    if after:
                        state["paths"][new_path] = new_origins
                    for origin, count in removed.items():
                        state["events"].append(
                            {
                                "sha": sha,
                                "at": stamp,
                                "origin": origin,
                                "origin_at": state["dates"][origin],
                                "path": old_path,
                                "lines": count,
                            }
                        )
                if added:
                    state["cohorts"].append({"sha": sha, "at": stamp, "lines": added})
                parent = sha
                state["head"] = sha
                state["sizes"].append({"sha": sha, "at": stamp, "loc": sum(map(len, state["paths"].values()))})
        observed = int(datetime.now(UTC).timestamp())
        if history and int(history[-1][1]) > observed:
            raise ValueError("Future-dated first-parent history")
        # Keep legacy compatible provenance and avoid rewriting a potentially huge unchanged cache.
        if policy and (offset != len(history) or state.get("git_policy") != policy):
            state["git_policy"] = policy
            if not write_json(cache, state) and progress:
                progress("Provenance cache could not be saved; results still computed.")
        return {
            "state": "available",
            "ref": ref,
            "head": parent,
            "observed_at": observed,
            "cohorts": state["cohorts"],
            "events": state["events"],
            "sizes": state["sizes"],
        }
    except (RuntimeError, ValueError, KeyError, OSError, subprocess.SubprocessError):
        return {"state": "unavailable", "reason": "First-parent provenance could not be established."}


def provenance_data(metadata: list, repositories: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Collect scoped provenance and coverage without treating disabled or failed data as zero."""
    by_name = {item["name"]: item.get("rework", {}) for item in metadata}
    events, cohorts, coverage = [], [], []
    for name in repositories:
        entry = by_name.get(name, {})
        coverage.append(
            {
                "repo": name,
                "state": entry.get("state", "unavailable"),
                "ref": entry.get("ref"),
                "observed_at": entry.get("observed_at"),
                "reason": entry.get("reason", ""),
            }
        )
        if entry.get("state") == "available":
            events.extend({"repo": name, **row} for row in entry["events"])
            cohorts.extend({"repo": name, **row} for row in entry["cohorts"])
    return (
        pd.DataFrame(events, columns=EVENT_COLUMNS),
        pd.DataFrame(cohorts, columns=COHORT_COLUMNS),
        pd.DataFrame(coverage, columns=["repo", "state", "ref", "observed_at", "reason"]),
    )


def epoch_bounds(start, end, tz: str) -> tuple[int, int]:
    """Return inclusive lower and exclusive upper local date bounds as UTC epoch seconds."""
    lower = pd.Timestamp(start).tz_localize(tz)
    upper = pd.Timestamp(pd.Timestamp(end).date() + timedelta(days=1)).tz_localize(tz)
    return int(lower.timestamp()), int(upper.timestamp())


def recent_rework(events: pd.DataFrame, coverage: pd.DataFrame, start, end, tz: str, window: int) -> pd.DataFrame:
    """Measure recently introduced deletions among all deletions in the observed period."""
    lower, upper = epoch_bounds(start, end, tz)
    rows = []
    for item in coverage.to_dict("records"):
        if item["state"] != "available":
            rows.append(
                {"repo": item["repo"], "deleted_lines": None, "recent_deleted_lines": None, "recent_rework_pct": None}
            )
            continue
        cutoff = min(upper - 1, int(item["observed_at"]))
        if cutoff < lower:
            rows.append(
                {
                    "repo": item["repo"],
                    "deleted_lines": None,
                    "recent_deleted_lines": None,
                    "recent_rework_pct": None,
                    "period_coverage": "unavailable",
                }
            )
            continue
        data = events[(events.repo == item["repo"]) & (events["at"] >= lower) & (events["at"] <= cutoff)]
        total = int(data.lines.sum())
        recent = int(data[(data["at"] - data.origin_at) <= window * 86400].lines.sum())
        rows.append(
            {
                "repo": item["repo"],
                "deleted_lines": total,
                "recent_deleted_lines": recent,
                "recent_rework_pct": recent / total * 100 if total else None,
                "period_coverage": "partial" if cutoff < upper - 1 else "complete",
            }
        )
    return pd.DataFrame(rows)


def historical_sizes(metadata: list, repositories: list[str], start, end, tz: str) -> pd.DataFrame:
    """Return delivered-history sizes and churn relative to the pre-period size, with matching scope."""
    lower, upper = epoch_bounds(start, end, tz)
    rows = []
    by_name = {item["name"]: item.get("rework", {}) for item in metadata}
    for name in repositories:
        entry = by_name.get(name, {})
        row = {
            "repo": name,
            "start_loc": None,
            "end_loc": None,
            "first_parent_churn": None,
            "relative_churn_start_loc_pct": None,
            "state": entry.get("state", "unavailable"),
        }
        if entry.get("state") == "available" and "sizes" in entry:
            cutoff = min(upper - 1, entry["observed_at"])
            before = [item["loc"] for item in entry["sizes"] if item["at"] < lower]
            after = [item["loc"] for item in entry["sizes"] if item["at"] <= cutoff]
            if cutoff >= lower:
                added = sum(item["lines"] for item in entry["cohorts"] if lower <= item["at"] <= cutoff)
                removed = sum(item["lines"] for item in entry["events"] if lower <= item["at"] <= cutoff)
                base = before[-1] if before else 0
                row.update(
                    start_loc=base,
                    end_loc=after[-1] if after else 0,
                    first_parent_churn=added + removed,
                    relative_churn_start_loc_pct=(added + removed) / base * 100 if base else None,
                    state="partial" if cutoff < upper - 1 else "available",
                )
        rows.append(row)
    return pd.DataFrame(rows)


def rework_hotspots(events: pd.DataFrame, start, end, tz: str, window: int, level: str) -> pd.DataFrame:
    """Rank historical removal paths in the separate first-parent provenance scope."""
    lower, upper = epoch_bounds(start, end, tz)
    data = events[(events["at"] >= lower) & (events["at"] < upper)].copy()
    data["directory"] = data.path.map(lambda p: str(Path(p).parent))
    data["recent"] = data.lines.where(data["at"] - data.origin_at <= window * 86400, 0)
    result = data.groupby(["repo", level], as_index=False).agg(
        deleted_lines=("lines", "sum"), recent_deleted_lines=("recent", "sum")
    )
    result["recent_rework_pct"] = result.recent_deleted_lines / result.deleted_lines * 100
    return result.sort_values("recent_deleted_lines", ascending=False)
