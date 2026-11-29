"""Extract Git history and persist repository analysis snapshots."""

# Security boundary: Git is a trusted PATH dependency; internal read-only commands use separate arguments.

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from contribution_analytics.file_classification import classification_signature, classify_path
from contribution_analytics.history_cache import history_records
from contribution_analytics.snapshots import new_snapshot, snapshot_path

RECORD = "\x1e"
FIELD = "\x1f"
CONVENTIONAL = re.compile(
    r"^(?P<type>feat|fix|refactor|docs|test|chore|perf|style|build|ci|revert)"
    r"(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?:",
    re.IGNORECASE,
)
LANGUAGES = {
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".py": "Python",
    ".sql": "SQL",
    ".json": "JSON",
    ".css": "CSS",
    ".scss": "SCSS",
    ".html": "HTML",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".sh": "Shell",
    ".md": "Markdown",
}


def run_git(repo: Path, *args: str, input_text: str | None = None) -> str:
    """Run a read-only Git command in a validated repository directory."""
    if not repo.is_dir():
        raise ValueError(f"Repository directory does not exist: {repo}")
    completed = subprocess.run(  # noqa: S603
        ["git", "-C", str(repo), *args],  # noqa: S607
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        input=input_text,
    )
    if completed.returncode:
        raise RuntimeError(completed.stderr.strip() or f"git {' '.join(args)} failed")
    return completed.stdout


def default_ref(repo: Path) -> str:
    """Return the configured remote default or a sensible local reference."""
    try:
        value = run_git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip()
        if value:
            return value
    except RuntimeError:
        pass
    local = set(run_git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines())
    for candidate in ("main", "master", "dev"):
        if candidate in local:
            return candidate
    return "HEAD"


def canonical(name: str, email: str, aliases: dict[str, str]) -> str:
    """Normalize an author only through explicit configured aliases."""
    keys = (email.strip().lower(), name.strip().lower())
    return next((aliases[key] for key in keys if key in aliases), name.strip() or email.strip() or "Unknown")


def classify_language(path: str) -> str:
    """Classify a file from its extension without inspecting its contents."""
    return LANGUAGES.get(Path(path).suffix.lower(), "Other")


def excluded(path: str, config: dict[str, Any]) -> bool:
    """Return whether a configured path exclusion covers a repository path."""
    pieces = Path(path).parts
    category = classify_path(path, config.get("generated_patterns", []))
    scope = config.get("file_scope", "all")
    return (
        any(part in config["exclude_dirs"] for part in pieces)
        or Path(path).name in config["exclude_files"]
        or scope == "source"
        and category != "source"
        or scope == "source_and_tests"
        and category not in {"source", "test"}
    )


def parse_numstat(lines: list[str]) -> tuple[int, int, int, list[str]]:
    """Parse Git numstat rows, retaining binary files without fake line counts."""
    added = deleted = binary = 0
    files: list[str] = []
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        add, remove, path = parts[0], parts[1], parts[-1]
        files.append(path)
        if add == "-" or remove == "-":
            binary += 1
        else:
            added += int(add)
            deleted += int(remove)
    return added, deleted, binary, files


def numstat_records(body: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse NUL-delimited numstat, including rename pairs and configured exclusions."""
    tokens = iter(body.removeprefix("\n").split("\0"))
    rows = []
    for token in tokens:
        if not token.strip():
            continue
        parts = token.split("\t", 2)
        if len(parts) != 3:
            continue
        added, deleted, path = parts
        old_path = path
        if not path:
            old_path, path = next(tokens), next(tokens)
        if excluded(path, config) or excluded(old_path, config):
            continue
        binary = added == "-" or deleted == "-"
        rows.append(
            {
                "path": path,
                "previous_path": old_path if old_path != path else "",
                "additions": 0 if binary else int(added),
                "deletions": 0 if binary else int(deleted),
                "is_binary": binary,
            }
        )
    return rows


def analyze_repo(
    name: str,
    repo: Path,
    config: dict[str, Any],
    ref: str | None = None,
    *,
    cache: Path | None = None,
    progress: Callable[[str], None] | None = None,
    fresh: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Extract unique commits and changed files from an arbitrary Git repository."""
    if not (repo / ".git").exists():
        raise ValueError(f"Not a Git repository: {repo}")
    fmt = FIELD.join(["%H", "%P", "%an", "%ae", "%cn", "%ce", "%aI", "%cI", "%s", "%D"])
    scope = config.get("history_scope", "all_refs")
    args = (
        [ref]
        if ref is not None
        else {
            "all_refs": ["--all"],
            "default_branch": [default_ref(repo)],
            "head": ["HEAD"],
            "first_parent": ["--first-parent", default_ref(repo)],
        }[scope]
    )
    chunks = history_records(repo, args, fmt, RECORD, FIELD, run_git, cache, progress, fresh)
    commits: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    for header, body in chunks:
        values = header.split(FIELD)
        if len(values) != 10 or values[0] in seen:
            continue
        seen.add(values[0])
        changed = numstat_records(body, config) if body else []
        added = sum(row["additions"] for row in changed)
        deleted = sum(row["deletions"] for row in changed)
        binary = sum(row["is_binary"] for row in changed)
        match = CONVENTIONAL.match(values[8])
        author = canonical(values[2], values[3], config["aliases"])
        is_bot = any(token.lower() in f"{values[2]} {values[3]}".lower() for token in config["bot_patterns"])
        item = {
            "repo": name,
            "sha": values[0],
            "parents": values[1].split(),
            "author_name": values[2],
            "author_email": values[3],
            "committer_name": values[4],
            "committer_email": values[5],
            "author_date": pd.Timestamp(values[6]),
            "committer_date": pd.Timestamp(values[7]),
            "message": values[8],
            "refs": values[9],
            "contributor": author,
            "is_bot": is_bot,
            "is_merge": len(values[1].split()) > 1,
            "commit_type": match.group("type").lower() if match else "nonconventional",
            "scope": match.group("scope") if match and match.group("scope") else "",
            "breaking": bool(match and match.group("breaking")),
            "additions": added,
            "deletions": deleted,
            "binary_files": binary,
            "files_changed": len(changed),
        }
        item["reverts_sha"] = ""
        if re.match(r"^revert(?:\b|:)", values[8], re.IGNORECASE):
            message = run_git(repo, "show", "-s", "--format=%B", values[0])
            reverted = re.search(r"(?m)^This reverts commit ([0-9a-f]{40,64})\.", message)
            if reverted:
                item["reverts_sha"] = reverted.group(1)
        commits.append(item)
        for row in changed:
            path = row["path"]
            files.append(
                {
                    **row,
                    "repo": name,
                    "sha": values[0],
                    "author_date": values[6],
                    "contributor": author,
                    "directory": str(Path(path).parent),
                    "language": classify_language(path),
                    "file_category": classify_path(path, config.get("generated_patterns", [])),
                    "is_merge": item["is_merge"],
                }
            )
    refs = run_git(
        repo, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes", "refs/tags"
    ).splitlines()
    meta = {
        "name": name,
        "path": str(repo),
        "default_ref": default_ref(repo),
        "refs": refs,
        "is_shallow": run_git(repo, "rev-parse", "--is-shallow-repository").strip() == "true",
        "file_classification": classification_signature(config),
        "history_scope": scope if ref is None else "explicit_ref",
        "history_ref": args[-1],
        "churn_schema": 2,
        "analyzed_at": datetime.now().astimezone().isoformat(),
    }
    commit_columns = [
        "repo",
        "sha",
        "parents",
        "author_name",
        "author_email",
        "committer_name",
        "committer_email",
        "author_date",
        "committer_date",
        "message",
        "refs",
        "contributor",
        "is_bot",
        "is_merge",
        "commit_type",
        "scope",
        "breaking",
        "additions",
        "deletions",
        "binary_files",
        "files_changed",
        "reverts_sha",
    ]
    file_columns = [
        "repo",
        "sha",
        "author_date",
        "contributor",
        "path",
        "directory",
        "language",
        "is_merge",
        "previous_path",
        "additions",
        "deletions",
        "is_binary",
        "file_category",
    ]
    return pd.DataFrame(commits, columns=commit_columns), pd.DataFrame(files, columns=file_columns), meta


def current_loc(name: str, repo: Path, config: dict[str, Any]) -> pd.DataFrame:
    """Measure readable, tracked source files without modifying the repository."""
    rows: list[dict[str, Any]] = []
    for raw_path in run_git(repo, "ls-files", "-z").split("\0"):
        if not raw_path or excluded(raw_path, config):
            continue
        path = repo / raw_path
        if path.is_symlink():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        lines = content.splitlines()
        nonempty = [line for line in lines if line.strip()]
        comments = sum(line.strip().startswith(("//", "#", "/*", "*", "--")) for line in nonempty)
        rows.append(
            {
                "repo": name,
                "path": raw_path,
                "directory": str(Path(raw_path).parent),
                "language": classify_language(raw_path),
                "file_category": classify_path(raw_path, config.get("generated_patterns", [])),
                "physical_loc": len(lines),
                "nonempty_loc": len(nonempty),
                "blank_loc": len(lines) - len(nonempty),
                "comment_loc": comments,
            }
        )
    columns = [
        "repo",
        "path",
        "directory",
        "language",
        "physical_loc",
        "nonempty_loc",
        "blank_loc",
        "comment_loc",
        "file_category",
    ]
    return pd.DataFrame(rows, columns=columns)


def save_data(
    output: Path, commits: pd.DataFrame, files: pd.DataFrame, loc: pd.DataFrame, metadata: list[dict[str, Any]]
) -> None:
    """Persist local analysis cache files, including private local metadata."""
    with new_snapshot(output) as folder, ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(frame.to_csv, folder / f"{label}.csv", index=False)
            for label, frame in {"commits": commits, "files": files, "loc": loc}.items()
        ]
        (folder / "metadata.json").write_text(json.dumps(metadata, separators=(",", ":")), encoding="utf-8")
        for job in jobs:
            job.result()  # Publish the generation only after every writer succeeds.


def load_data(output: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict[str, Any]]]:
    """Load locally cached analysis data and normalize commit timestamps."""
    output = snapshot_path(output)
    frames = [
        pd.read_csv(output / f"{label}.csv", dtype={"repo": str}, memory_map=True)
        for label in ("commits", "files", "loc")
    ]
    commits = frames[0]
    for column in ("author_date", "committer_date"):
        if column in commits:
            commits[column] = pd.to_datetime(commits[column], utc=True)
    return commits, frames[1], frames[2], json.loads((output / "metadata.json").read_text(encoding="utf-8"))
