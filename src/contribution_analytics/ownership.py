"""Read-only surviving-line attribution on an explicit committed tree."""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from contribution_analytics.blob_reader import BlobReader
from contribution_analytics.disk_cache import fingerprint, read_cache, write_cache
from contribution_analytics.file_classification import classification_signature
from contribution_analytics.git import canonical, default_ref, excluded, run_git
from contribution_analytics.history_cache import file_digest, git_policy


def tracked_blobs(repo: Path, head: str):
    """Yield regular blob IDs and POSIX paths from a committed tree."""
    for record in run_git(repo, "ls-tree", "-rz", head).split("\0"):
        if record:
            info, path = record.split("\t", 1)
            mode, kind, oid = info.split()
            if kind == "blob" and mode.startswith("100"):
                yield mode, oid, path


def porcelain_counts(repo: Path, head: str, path: str, aliases: dict) -> Counter:
    """Count canonical identities from line porcelain; never retain source text or email."""
    counts = Counter()
    name, email = "", ""
    for line in run_git(repo, "blame", "--line-porcelain", head, "--", path).splitlines():
        if line.startswith("author "):
            name = line.removeprefix("author ")
        elif line.startswith("author-mail "):
            email = line.removeprefix("author-mail ").strip("<>")
        elif line.startswith("\t"):
            counts[canonical(name, email, aliases)] += 1
    return counts


def blame_counts(repo: Path, head: str, path: str, aliases: dict) -> Counter:
    """Use compact blame ranges instead of repeating metadata and source for every line."""
    try:
        identities, ranges = {}, []
        current, name, email = None, None, None
        for line in run_git(repo, "blame", "--incremental", head, "--", path).splitlines():
            if match := re.fullmatch(r"([0-9a-f]{40}|[0-9a-f]{64}) (\d+) (\d+) (\d+)", line):
                oid, _, final, count = match.groups()
                current = (oid, int(final), int(count))
                name, email = None, None
            elif line.startswith("author "):
                name = line.removeprefix("author ")
            elif line.startswith("author-mail "):
                email = line.removeprefix("author-mail ").strip("<>")
            elif line.startswith("filename ") and current:
                oid, final, count = current
                if name is not None and email is not None:
                    identities[oid] = canonical(name, email, aliases)
                ranges.append((final, count, identities[oid]))
                current = None
        counts, next_line = Counter(), 1
        for final, count, identity in sorted(ranges):
            if final != next_line or count <= 0:
                raise ValueError("Invalid blame range coverage")
            counts[identity] += count
            next_line += count
        if current or not ranges:
            raise ValueError("Incomplete blame ranges")
        return counts
    except (RuntimeError, OSError, ValueError, KeyError):
        return porcelain_counts(repo, head, path, aliases)


def ownership_policy(repo: Path, config: dict) -> str | None:
    """Disable reuse when an external blame/mailmap policy cannot be fingerprinted safely."""
    policy = git_policy(repo, run_git)
    if not policy:
        return None
    options = run_git(repo, "config", "--null", "--list").split("\0")
    if any(option.split("\n", 1)[0].lower().startswith(("mailmap.", "blame.")) for option in options):
        return None
    return fingerprint(
        ["ownership-v2", policy, file_digest(repo / ".mailmap"), config["aliases"], classification_signature(config)]
    )


def unchanged_paths(repo: Path, old: str, head: str) -> set[str] | None:
    """Return changed paths only for proven linear ancestry; merges and rewrites require fresh blame."""
    if old == head:
        return set()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", old):
        return None
    try:
        revisions = [
            line.split()
            for line in run_git(repo, "rev-list", "--first-parent", "--parents", f"{old}..{head}").splitlines()
        ]
        if not revisions or revisions[0][0] != head or any(len(row) != 2 for row in revisions):
            return None
        if revisions[-1][1] != old or any(a[1] != b[0] for a, b in zip(revisions, revisions[1:])):
            return None
        changed = run_git(
            repo,
            "diff-tree",
            "--stdin",
            "--no-commit-id",
            "--name-only",
            "-r",
            "-z",
            "--no-renames",
            input_text="\n".join(row[0] for row in revisions) + "\n",
        )
        return set(changed.split("\0")) - {""}
    except (RuntimeError, ValueError, OSError):
        return None


def collect_ownership(
    repo: Path,
    config: dict,
    cache: Path,
    *,
    progress: Callable[[str], None] | None = None,
    fresh: bool = False,
    reader: BlobReader | None = None,
) -> dict:
    """Reuse unchanged path attribution only across a proven single-parent history extension."""
    if not config.get("ownership_enabled", False):
        return {"state": "disabled", "reason": "Enable ownership_enabled."}
    try:
        if run_git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
            return {"state": "unavailable", "reason": "Full history required for blame attribution."}
        head = run_git(repo, "rev-parse", default_ref(repo)).strip()
        signature = ownership_policy(repo, config)
        saved = read_cache(cache, signature) if signature and not fresh else {}
        old_head = saved.get("head")
        previous = saved.get("files", {})
        if not isinstance(previous, dict):
            previous = {}
        changed = unchanged_paths(repo, old_head, head) if isinstance(old_head, str) else None
        if changed is None:
            previous = {}
            changed = set()
        result = saved.get("result", {})
        if old_head == head and result.get("state") == "available":
            if progress:
                progress("using cached blame attribution for unchanged head and settings")
            return result
        rows, entries, failures, reused, computed = [], {}, 0, 0, 0
        with nullcontext(reader) if reader is not None else BlobReader(repo) as reader:
            for index, (mode, oid, path) in enumerate(tracked_blobs(repo, head), 1):
                if progress and (index == 1 or index % 100 == 0):
                    progress(f"blame: scanned {index} tracked blobs")
                if excluded(path, config):
                    continue
                try:
                    cached = previous.get(path)
                    if (
                        path not in changed
                        and isinstance(cached, dict)
                        and cached.get("oid") == oid
                        and isinstance(cached.get("records"), list)
                    ):
                        records = cached["records"]
                        reused += 1
                    else:
                        computed += 1
                        lines = reader.lines(oid, mode)
                        counts = blame_counts(repo, head, path, config["aliases"]) if lines else Counter()
                        if sum(counts.values()) != len(lines):
                            raise ValueError("Blame coverage mismatch")
                        records = [
                            {"path": path, "contributor": name, "lines": count} for name, count in counts.items()
                        ]
                    entries[path] = {"oid": oid, "records": records}
                    rows.extend(records)
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
                    failures += 1
        state = "partial" if rows and failures else "unavailable" if failures else "available"
        result = {
            "signature": signature,
            "state": state,
            "head": head,
            "records": rows,
            "failed_files": failures,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "reason": f"{failures} files failed.",
        }
        if (
            signature
            and not write_cache(cache, signature, {"head": head, "files": entries, "result": result})
            and progress
        ):
            progress("Blame cache could not be saved; results still collected.")
        if progress:
            progress(f"blame: {reused} unchanged files reused, {computed} processed, {failures} failed")
        return result
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        return {"state": "unavailable", "reason": "Could not collect committed line attribution."}


def ownership_rows(ctx) -> pd.DataFrame:
    """Report repository and contributor surviving-line shares on collected default-ref trees."""
    rows = []
    for item in ctx.metadata:
        if item["name"] not in ctx.repositories:
            continue
        entry = item.get("ownership", {})
        if entry.get("state") not in {"available", "partial"}:
            continue
        totals = Counter()
        for row in entry["records"]:
            totals[row["contributor"]] += row["lines"]
        total = sum(totals.values())
        hhi = sum((count / total) ** 2 for count in totals.values()) if total else None
        cumulative = 0
        threshold_count = None
        for index, (_, count) in enumerate(totals.most_common(), 1):
            cumulative += count
            if cumulative >= total / 2:
                threshold_count = index
                break
        cumulative = 0
        for index, (name, lines) in enumerate(totals.most_common(), 1):
            cumulative += lines
            rows.append(
                {
                    "repo": item["name"],
                    "contributor": name,
                    "lines": lines,
                    "share_pct": 100 * lines / total,
                    "hhi": hhi,
                    "rank": index,
                    "cumulative_share_pct": 100 * cumulative / total,
                    "contributors_to_50pct_lines": threshold_count,
                }
            )
    return pd.DataFrame(rows)


def ownership_files(ctx) -> pd.DataFrame:
    """Identify primary surviving-line contributor and attribution concentration by file."""
    rows = []
    for item in ctx.metadata:
        if item["name"] not in ctx.repositories:
            continue
        entry = item.get("ownership", {})
        if entry.get("state") not in {"available", "partial"} or not entry.get("records"):
            continue
        for path, group in pd.DataFrame(entry["records"]).groupby("path"):
            ranked = group.groupby("contributor").lines.sum().sort_values(ascending=False)
            total = ranked.sum()
            rows.append(
                {
                    "repo": item["name"],
                    "path": path,
                    "contributors": len(ranked),
                    "lines": int(total),
                    "primary_contributor": ranked.index[0],
                    "primary_share_pct": 100 * ranked.iloc[0] / total,
                    "hhi": (ranked / total).pow(2).sum(),
                }
            )
    return pd.DataFrame(rows)
