"""Incremental ordinary Git numstat extraction, keeping reachability and decorations live."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Callable
from pathlib import Path

from contribution_analytics.disk_cache import fingerprint, read_cache, write_cache


def file_digest(path: Path) -> str | None:
    """Hash Git attribute or policy files, not application source."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def git_policy(repo: Path, run: Callable) -> str | None:
    """Fingerprint mutable diff/blame policies; bypass caching for unsupported histories."""
    try:
        if run(repo, "rev-parse", "--is-shallow-repository").strip() != "false":
            return None
        if run(repo, "for-each-ref", "--format=%(refname)", "refs/replace").strip():
            return None
        grafts = Path(run(repo, "rev-parse", "--path-format=absolute", "--git-path", "info/grafts").strip())
        if grafts.exists() or any(key in os.environ for key in ("GIT_GRAFT_FILE", "GIT_REPLACE_REF_BASE")):
            return None
        paths = [Path(run(repo, "rev-parse", "--path-format=absolute", "--git-path", "info/attributes").strip())]
        # These Git variables resolve the effective system and user attribute locations.
        for variable in ("GIT_ATTR_SYSTEM", "GIT_ATTR_GLOBAL"):
            paths.extend(Path(line) for line in run(repo, "var", variable).splitlines() if line)
        index = run(repo, "ls-files", "--cached", "--stage", "-z", "--", ":(glob)**/.gitattributes")
        attrs = run(repo, "ls-files", "--cached", "--others", "-z", "--", ":(glob)**/.gitattributes")
        paths.extend(repo / path for path in sorted(set(attrs.split("\0")) - {""}))
        # External diff/text conversion commands may change without changing Git config.
        config = run(repo, "config", "--null", "--list")
        keys = [item.split("\n", 1)[0].lower() for item in config.split("\0")]
        if "GIT_EXTERNAL_DIFF" in os.environ or any(
            key == "diff.external" or key.startswith("diff.") and key.endswith((".command", ".textconv"))
            for key in keys
        ):
            return None
        # Git config includes local, global and system options. Only its hash is persisted.
        return fingerprint(
            [
                "git-policy-v1",
                str(repo.resolve()),
                run(repo, "--version"),
                config,
                index,
                [(str(path), file_digest(path)) for path in paths],
                {k: v for k, v in os.environ.items() if k.startswith("GIT_")},
            ]
        )
    except (RuntimeError, ValueError, OSError):
        return None


def split_records(raw: str, separator: str) -> list[tuple[str, str]]:
    """Retain Git's original record header and raw NUL-delimited numstat body."""
    result = []
    for chunk in raw.split(separator):
        if chunk.strip():
            header, *body = chunk.split("\n", 1)
            result.append((header, body[0] if body else ""))
    return result


def history_records(
    repo: Path,
    args: list[str],
    fmt: str,
    record: str,
    field: str,
    run: Callable,
    cache: Path | None,
    progress: Callable | None = None,
    fresh: bool = False,
) -> list[tuple[str, str]]:
    """Read new diffs in one bulk Git process and re-evaluate current history/decorations every run."""
    signature = git_policy(repo, run) if cache is not None else None
    log_options = ["--date=iso-strict", f"--format={record}{fmt}", "--no-diff-merges", "-M", "--numstat", "-z"]
    saved = read_cache(cache, signature) if signature and not fresh else {}
    if not saved:
        records = split_records(run(repo, "log", *args, *log_options), record)
        if progress:
            progress(f"Git numstat: full extraction ({len(records)} commit records)")
    else:
        headers = split_records(run(repo, "log", *args, "--no-patch", "-z", f"--format={record}{fmt}"), record)
        shas = [header.split(field, 1)[0] for header, _ in headers]
        if not all(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha) for sha in shas):
            # A control character in an unusual Git message must not become stdin revision syntax.
            return split_records(run(repo, "log", *args, *log_options), record)
        missing = [sha for sha in shas if not isinstance(saved.get(sha), str)]
        if progress:
            progress(f"Git numstat: {len(shas) - len(missing)} cached, {len(missing)} new commit records")
        if missing:
            raw = run(repo, "log", "--no-walk=unsorted", "--stdin", *log_options, input_text="\n".join(missing) + "\n")
            saved.update({header.split(field, 1)[0]: body for header, body in split_records(raw, record)})
        if any(not isinstance(saved.get(sha), str) for sha in shas):
            # Never turn incomplete Git output into empty change statistics.
            records = split_records(run(repo, "log", *args, *log_options), record)
        else:
            records = [(header, saved[sha]) for (header, _), sha in zip(headers, shas, strict=True)]
    if signature:
        # Prune commits no longer reachable in this scope. Rewrite/deletion cannot retain stale rows.
        to_save = {header.split(field, 1)[0]: body for header, body in records}
        if not write_cache(cache, signature, to_save) and progress:
            progress("Git numstat cache could not be saved; results still computed.")
    elif cache is not None and progress:
        progress("Git numstat cache bypassed: shallow, replaced or unsupported Git policy.")
    return records
