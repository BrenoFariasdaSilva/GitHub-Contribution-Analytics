"""Read-only surviving-line attribution on an explicit committed tree."""
from __future__ import annotations

import hashlib
import json
import subprocess
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from contribution_analytics.blob_reader import BlobReader
from contribution_analytics.file_classification import classification_signature
from contribution_analytics.git import canonical, default_ref, excluded, run_git


def tracked_blobs(repo: Path, head: str):
    """Yield regular blob IDs and POSIX paths from a committed tree."""
    for record in run_git(repo, "ls-tree", "-rz", head).split("\0"):
        if record:
            info, path = record.split("\t", 1)
            mode, kind, oid = info.split()
            if kind == "blob" and mode.startswith("100"):
                yield mode, oid, path


def blame_counts(repo: Path, head: str, path: str, aliases: dict) -> Counter:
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


def collect_ownership(repo: Path, config: dict, cache: Path,
                      *, progress: Callable[[str], None] | None = None) -> dict:
    """Cache committed attribution by repository, resolved head and relevant settings."""
    if not config.get("ownership_enabled", False):
        return {"state": "disabled", "reason": "Enable ownership_enabled."}
    try:
        if run_git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
            return {"state": "unavailable", "reason": "Full history required for blame attribution."}
        head = run_git(repo, "rev-parse", default_ref(repo)).strip()
        policy = [str(repo.resolve()), head, config["exclude_dirs"], config["exclude_files"], config["aliases"],
                  classification_signature(config)]
        signature = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
        try:
            saved = json.loads(cache.read_text(encoding="utf-8"))
            if saved.get("signature") == signature and saved.get("state") == "available":
                if progress:
                    progress("using cached blame attribution for unchanged head and settings")
                return saved
        except (OSError, ValueError):
            pass
        rows, failures = [], 0
        with BlobReader(repo) as reader:
            for index, (mode, oid, path) in enumerate(tracked_blobs(repo, head), 1):
                if progress and (index == 1 or index % 100 == 0):
                    progress(f"blame: scanned {index} tracked blobs")
                if excluded(path, config):
                    continue
                try:
                    lines = reader.lines(oid, mode)
                    if not lines:
                        continue
                    counts = blame_counts(repo, head, path, config["aliases"])
                    if sum(counts.values()) != len(lines):
                        raise ValueError("Blame coverage mismatch")
                    rows.extend({"path": path, "contributor": name, "lines": count} for name, count in counts.items())
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
                    failures += 1
        state = "partial" if rows and failures else "unavailable" if failures else "available"
        result = {"signature": signature, "state": state, "head": head, "records": rows, "failed_files": failures,
                  "fetched_at": datetime.now(timezone.utc).isoformat(), "reason": f"{failures} files failed."}
        cache.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache.with_suffix(".tmp")
        temporary.write_text(json.dumps(result), encoding="utf-8")
        temporary.replace(cache)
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
            rows.append({"repo": item["name"], "contributor": name, "lines": lines, "share_pct": 100 * lines / total,
                         "hhi": hhi, "rank": index, "cumulative_share_pct": 100 * cumulative / total,
                         "contributors_to_50pct_lines": threshold_count})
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
            rows.append({"repo": item["name"], "path": path, "contributors": len(ranked), "lines": int(total),
                         "primary_contributor": ranked.index[0], "primary_share_pct": 100 * ranked.iloc[0] / total,
                         "hhi": (ranked / total).pow(2).sum()})
    return pd.DataFrame(rows)
