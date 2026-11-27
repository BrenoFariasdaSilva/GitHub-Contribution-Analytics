"""Repository-group boundaries shared by the dashboard and CLI exports."""

from __future__ import annotations

import hashlib
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

import pandas as pd

from contribution_analytics.branding import filename_slug

FILTER_PARAMS = ("repo", "repos", "contributor", "humans", "start", "end")


def repository_tabs(config: dict[str, Any]) -> dict[str, list[str]]:
    """Return case-insensitively sorted tabs, or a single implicit tab for legacy settings."""
    if "tabs" in config:
        return {
            name: list(config["tabs"][name]["repositories"])
            for name in sorted(config["tabs"], key=str.casefold)
        }
    return {"All repositories": list(config["repositories"])}


def resolve_tab(tabs: dict[str, list[str]], requested: str | None) -> str:
    """Select a valid requested tab or the first tab in display order."""
    return requested if requested in tabs else next(iter(tabs))


def switch_tab(
    tabs: dict[str, list[str]], state: MutableMapping, params: MutableMapping
) -> None:
    """Reset group-dependent navigation only on a real switch; retain the current section."""
    selected = state.get("tab_selector")
    if selected not in tabs:
        selected = resolve_tab(tabs, params.get("tab"))
        state["tab_selector"] = selected
    if selected != params.get("tab"):
        # A new widget identity is needed even when two tabs share filter options.
        state["tab_generation"] = state.get("tab_generation", 0) + 1
        for key in FILTER_PARAMS:
            if key in params:
                del params[key]
    params["tab"] = selected


def scope_data(
    commits: pd.DataFrame,
    files: pd.DataFrame,
    loc: pd.DataFrame,
    metadata: list[dict[str, Any]],
    repositories: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict[str, Any]]]:
    """Restrict all data sources to the active repository group, including metadata."""
    return (
        commits[commits.repo.isin(repositories)],
        files[files.repo.isin(repositories)],
        loc[loc.repo.isin(repositories)],
        [item for item in metadata if item.get("name") in repositories],
    )


def matching_file_changes(files: pd.DataFrame, commits: pd.DataFrame) -> pd.DataFrame:
    """Match repository and SHA together, since forks can share commit hashes."""
    file_keys = pd.MultiIndex.from_frame(files[["repo", "sha"]])
    commit_keys = pd.MultiIndex.from_frame(commits[["repo", "sha"]])
    return files[file_keys.isin(commit_keys)]


def tab_export_dir(root: Path, config: dict[str, Any], tab: str) -> Path:
    """Return isolated, traversal-safe export directories; keep legacy paths unchanged."""
    if "tabs" not in config:
        return root / "exports"
    digest = hashlib.sha256(tab.encode("utf-8")).hexdigest()[:12]
    return root / "exports" / "tabs" / f"{filename_slug(tab)[:60]}-{digest}"
