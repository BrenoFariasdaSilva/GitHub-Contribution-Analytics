"""Optional Python AST complexity on committed source; never execute target code."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from contribution_analytics.blob_reader import BlobReader
from contribution_analytics.disk_cache import fingerprint, read_cache, write_cache
from contribution_analytics.git import default_ref, excluded, run_git
from contribution_analytics.ownership import tracked_blobs

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
BRANCH = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.Assert)


def own_nodes(node: ast.AST):
    """Traverse one function without attributing nested function/class bodies to its parent."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (*FUNCTION, ast.ClassDef, ast.Lambda)):
            continue
        yield child
        yield from own_nodes(child)


def python_complexity(text: str) -> list[dict]:
    """Count explicit decisions, boolean terms and comprehension branches per Python function."""
    tree = ast.parse(text)
    rows = []
    for node in ast.walk(tree):
        if not isinstance(node, FUNCTION):
            continue
        complexity = 1
        body = ast.Module(body=node.body, type_ignores=[])
        for child in own_nodes(body):
            if isinstance(child, BRANCH):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                complexity += len(child.values) - 1
            elif isinstance(child, ast.comprehension):
                complexity += 1 + len(child.ifs)
            elif isinstance(child, ast.Match):
                complexity += sum(
                    not (isinstance(case.pattern, ast.MatchAs) and case.pattern.pattern is None and case.guard is None)
                    for case in child.cases
                )
        rows.append(
            {
                "function": node.name,
                "line": node.lineno,
                "length": node.end_lineno - node.lineno + 1,
                "complexity": complexity,
                "documented": ast.get_docstring(node) is not None,
            }
        )
    return rows


def collect_quality(
    repo: Path,
    config: dict,
    *,
    progress: Callable[[str], None] | None = None,
    cache: Path | None = None,
    fresh: bool = False,
    reader: BlobReader | None = None,
) -> dict:
    """Read committed Python blobs, record coverage, and store only derived observations."""
    if not config.get("code_quality_enabled", False):
        return {"state": "disabled", "reason": "Enable code_quality_enabled."}
    try:
        head = run_git(repo, "rev-parse", default_ref(repo)).strip()
        rows, parsed, failed, unsupported = [], 0, 0, 0
        signature = fingerprint(["python-ast-v1", str(repo.resolve()), list(sys.version_info)])
        if (
            "GIT_REPLACE_REF_BASE" in os.environ
            or run_git(repo, "for-each-ref", "--format=%(refname)", "refs/replace").strip()
        ):
            cache = None  # Blob identity is not immutable when Git object replacement is active.
        saved = {} if fresh else read_cache(cache, signature)
        measured = {}
        reused = 0
        with nullcontext(reader) if reader is not None else BlobReader(repo) as reader:
            for index, (_, oid, path) in enumerate(tracked_blobs(repo, head), 1):
                if progress and (index == 1 or index % 100 == 0):
                    progress(f"Python quality: scanned {index} tracked blobs")
                if excluded(path, config):
                    continue
                if Path(path).suffix.lower() != ".py":
                    unsupported += 1
                    continue
                try:
                    observations = measured.get(oid, saved.get(oid)) if cache is not None else None
                    if isinstance(observations, list):
                        reused += 1
                    else:
                        observations = python_complexity(reader.read(oid).decode("utf-8"))
                    measured[oid] = observations
                    rows.extend({"path": path, **row} for row in observations)
                    parsed += 1
                except (SyntaxError, UnicodeError, ValueError, RuntimeError, OSError, subprocess.SubprocessError):
                    failed += 1
        if not write_cache(cache, signature, measured) and progress:
            progress("Python AST cache could not be saved; results still collected.")
        if progress:
            progress(f"Python quality: {reused} reused, {parsed - reused} parsed, {failed} failed")
        state = "partial" if failed and parsed else "unavailable" if failed else "available"
        return {
            "state": state,
            "head": head,
            "records": rows,
            "parsed_files": parsed,
            "failed_files": failed,
            "unsupported_files": unsupported,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "reason": f"Python-only: {parsed} parsed, {failed} failed, {unsupported} other files excluded.",
        }
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
        return {"state": "unavailable", "reason": "Could not analyze committed Python source."}


def quality_functions(ctx) -> pd.DataFrame:
    """Return measured function complexity without conflating other languages with zero."""
    rows = []
    for item in ctx.metadata:
        if item["name"] in ctx.repositories and item.get("quality", {}).get("state") in {"available", "partial"}:
            rows.extend({"repo": item["name"], **row} for row in item["quality"]["records"])
    return pd.DataFrame(rows)


def quality_summary(ctx) -> pd.DataFrame:
    """Summarize measured Python functions and explicit coverage per repository."""
    rows = []
    for item in ctx.metadata:
        entry = item.get("quality", {})
        if item["name"] not in ctx.repositories or entry.get("state") not in {"available", "partial"}:
            continue
        frame = pd.DataFrame(entry["records"])
        row = {
            "repo": item["name"],
            "parsed_python_files": entry["parsed_files"],
            "failed_python_files": entry["failed_files"],
            "unsupported_files": entry["unsupported_files"],
            "functions": len(frame),
        }
        if not frame.empty:
            row.update(
                median_complexity=frame.complexity.median(),
                p95_complexity=frame.complexity.quantile(0.95),
                median_function_length=frame.length.median(),
                documented_pct=100 * frame.documented.mean(),
            )
        rows.append(row)
    return pd.DataFrame(rows)
