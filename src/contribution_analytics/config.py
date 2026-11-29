"""Load and validate repository analytics configuration."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml


def validate_repo_url(url: str) -> None:
    """Accept Git HTTPS, SSH, and local file URLs without credentials or option injection."""
    if not isinstance(url, str) or not url or any(char.isspace() or ord(char) < 32 for char in url):
        raise ValueError("URL must be a nonempty Git URL without whitespace")
    try:
        if url.startswith("git@") and ":" in url:
            host, path = url[4:].split(":", 1)
            valid = bool(re.fullmatch(r"[A-Za-z0-9.-]+", host) and not host.startswith("-"))
        else:
            parts = urlsplit(url)
            path = parts.path
            valid = (
                parts.scheme in {"https", "ssh", "file"}
                and not parts.query
                and not parts.fragment
                and not parts.password
                and (
                    parts.scheme == "file"
                    and not parts.netloc
                    or parts.scheme != "file"
                    and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]*", parts.hostname or ""))
                )
                and (parts.scheme != "https" or not parts.username)
                and (
                    parts.scheme != "ssh"
                    or not parts.username
                    or bool(re.fullmatch(r"[A-Za-z0-9._-]+", parts.username))
                )
            )
            _ = parts.port
    except ValueError:
        valid, path = False, ""
    segments = unquote(path).split("/")
    valid = (
        valid
        and bool(segments[-1])
        and all(segment not in {".", ".."} and not segment.startswith("-") for segment in segments if segment)
    )
    valid = valid and not any(char in url for char in ("\\", "%"))
    if not valid:
        raise ValueError("Unsafe or malformed Git URL; use HTTPS, SSH, or file URL without credentials")


def config_path(explicit_path: str | Path | None, root: Path) -> Path:
    """Resolve an explicit, environment-provided, or default settings path."""
    return Path(explicit_path or os.environ.get("CONTRIBUTION_ANALYTICS_CONFIG", root / "settings.yaml"))


def load_config(path: str | Path) -> dict[str, Any]:
    """Load and validate editable YAML configuration without expanding secrets."""
    with Path(path).open(encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}
    if not isinstance(config, dict):
        raise ValueError("Settings must be a YAML mapping")
    if "tabs" in config:
        if "repositories" in config:
            raise ValueError("Use either settings.tabs or settings.repositories, not both")
        tabs = config["tabs"]
        if not isinstance(tabs, dict) or not tabs:
            raise ValueError("settings.tabs requires at least one named tab")
        repos = {}
        for tab, group in tabs.items():
            if not isinstance(tab, str) or not tab.strip() or not isinstance(group, dict):
                raise ValueError("settings.tabs requires nonempty tab names and mappings")
            members = group.get("repositories")
            if not isinstance(members, dict) or not members:
                raise ValueError(f"Tab {tab!r} requires named repositories")
            for name, item in members.items():
                if name in repos:
                    raise ValueError(f"Repository {name!r} appears in multiple tabs; use unique repository names")
                repos[name] = item
        # The existing CLI and cache use one globally unique repository name per source.
        config["repositories"] = repos
    else:
        repos = config.get("repositories", {})
    if not isinstance(repos, dict) or not repos:
        raise ValueError("settings.repositories requires named repositories with paths or URLs")
    for name, item in repos.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(item, dict):
            raise ValueError("settings.repositories requires named repository mappings")
        has_path, has_url = "path" in item, "url" in item
        if has_path == has_url:
            raise ValueError(f"Repository {name!r} must specify exactly one of path or url")
        if has_url:
            try:
                validate_repo_url(item["url"])
            except ValueError as error:
                raise ValueError(f"Repository {name!r}: {error}") from error
        elif not isinstance(item["path"], str) or not item["path"].strip():
            raise ValueError(f"Repository {name!r}: path must be a nonempty string")
    config.setdefault("timezone", "America/Sao_Paulo")
    config.setdefault("aliases", {})
    contributor_logins = config.setdefault("github_contributor_logins", {})
    if not isinstance(contributor_logins, dict) or any(
        not isinstance(name, str)
        or not name.strip()
        or not isinstance(logins, list)
        or not all(isinstance(login, str) and re.fullmatch(r"[A-Za-z0-9-]+(?:\[bot\])?", login) for login in logins)
        for name, logins in contributor_logins.items()
    ):
        raise ValueError("github_contributor_logins must map contributor names to lists of GitHub logins")
    config.setdefault("exclude_dirs", [])
    config.setdefault("exclude_files", [])
    config.setdefault("bot_patterns", [])
    try:
        ZoneInfo(str(config["timezone"]))
    except ZoneInfoNotFoundError as error:
        raise ValueError(f"Invalid timezone: {config['timezone']}") from error
    config.setdefault("display_name", "")
    config.setdefault("github_enabled", True)
    if not isinstance(config["github_enabled"], bool):
        raise ValueError("github_enabled must be a YAML boolean")
    config.setdefault("rework_enabled", False)
    if not isinstance(config["rework_enabled"], bool):
        raise ValueError("rework_enabled must be a YAML boolean")
    config.setdefault("github_deep_enabled", False)
    if not isinstance(config["github_deep_enabled"], bool):
        raise ValueError("github_deep_enabled must be a YAML boolean")
    config.setdefault("history_scope", "all_refs")
    if config["history_scope"] not in ("all_refs", "default_branch", "head", "first_parent"):
        raise ValueError("Invalid history_scope; choose all_refs, default_branch, head or first_parent")
    config.setdefault("file_scope", "all")
    if config["file_scope"] not in ("all", "source", "source_and_tests"):
        raise ValueError("Invalid file_scope")
    patterns = config.setdefault("generated_patterns", [])
    if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
        raise ValueError("generated_patterns must be a list of glob strings")
    config.setdefault("ownership_enabled", False)
    if not isinstance(config["ownership_enabled"], bool):
        raise ValueError("ownership_enabled must be a YAML boolean")
    config.setdefault("github_actions_enabled", False)
    if not isinstance(config["github_actions_enabled"], bool):
        raise ValueError("github_actions_enabled must be a YAML boolean")
    config.setdefault("code_quality_enabled", False)
    if not isinstance(config["code_quality_enabled"], bool):
        raise ValueError("code_quality_enabled must be a YAML boolean")
    workers = config.setdefault("github_workers", 1)
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError("github_workers must be an integer from 1 to 4")
    hours = config.setdefault("github_pr_cache_hours", 0)
    if type(hours) is not int or not 0 <= hours <= 720:
        raise ValueError("github_pr_cache_hours must be an integer from 0 to 720")
    if config.setdefault("github_transport", "cli") not in ("cli", "http", "auto"):
        raise ValueError("github_transport must be cli, http or auto")
    batch = config.setdefault("github_graphql_batch_size", 0)
    if type(batch) is not int or not 0 <= batch <= 25:
        raise ValueError("github_graphql_batch_size must be an integer from 0 to 25")
    if type(config.setdefault("github_actions_incremental_enabled", False)) is not bool:
        raise ValueError("github_actions_incremental_enabled must be a YAML boolean")
    actions_minutes = config.setdefault("github_actions_cache_minutes", 0)
    if type(actions_minutes) is not int or not 0 <= actions_minutes <= 60:
        raise ValueError("github_actions_cache_minutes must be an integer from 0 to 60")
    reconcile = config.setdefault("github_full_reconcile_hours", 168)
    if type(reconcile) is not int or not 1 <= reconcile <= 720:
        raise ValueError("github_full_reconcile_hours must be an integer from 1 to 720")
    snapshot_minutes = config.setdefault("github_snapshot_cache_minutes", 0)
    if type(snapshot_minutes) is not int or not 0 <= snapshot_minutes <= 60:
        raise ValueError("github_snapshot_cache_minutes must be an integer from 0 to 60")
    if type(config.setdefault("github_incremental_enabled", False)) is not bool:
        raise ValueError("github_incremental_enabled must be a YAML boolean")
    if type(config.setdefault("github_conditional_requests", False)) is not bool:
        raise ValueError("github_conditional_requests must be a YAML boolean")
    concurrency = config.setdefault("github_global_max_concurrency", 4)
    if type(concurrency) is not int or not 1 <= concurrency <= 4:
        raise ValueError("github_global_max_concurrency must be an integer from 1 to 4")
    repository_workers = config.setdefault("repository_workers", 1)
    if type(repository_workers) is not int or not 1 <= repository_workers <= 8:
        raise ValueError("repository_workers must be an integer from 1 to 8")
    if config.setdefault("startup_mode", "refresh_first") not in ("refresh_first", "stale_while_revalidate"):
        raise ValueError("startup_mode must be refresh_first or stale_while_revalidate")
    if type(config.setdefault("incremental_exports", False)) is not bool:
        raise ValueError("incremental_exports must be a YAML boolean")
    if type(config.setdefault("png_on_demand", False)) is not bool:
        raise ValueError("png_on_demand must be a YAML boolean")
    if type(config.setdefault("performance_history_enabled", False)) is not bool:
        raise ValueError("performance_history_enabled must be a YAML boolean")
    return config
