"""Validate whether an earlier processed generation is compatible with current settings."""

from __future__ import annotations

import json
from pathlib import Path

from contribution_analytics.disk_cache import fingerprint
from contribution_analytics.snapshots import snapshot_path


def source_signature(item: dict, config: dict) -> str:
    """Fingerprint source identity and measurement policy without exposing local paths."""
    keys = (
        "history_scope",
        "file_scope",
        "generated_patterns",
        "exclude_dirs",
        "exclude_files",
        "aliases",
        "bot_patterns",
        "github_enabled",
        "github_deep_enabled",
        "github_actions_enabled",
        "rework_enabled",
        "ownership_enabled",
        "code_quality_enabled",
    )
    return fingerprint(["source-policy-v1", item, {key: config.get(key) for key in keys}])


def compatible_snapshot(root: Path, config: dict, auth_scope: str | None = None) -> bool:
    """Reject legacy or incompatible cache populations before asynchronous startup."""
    try:
        folder = snapshot_path(root / "data" / "processed")
        metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        sources = config["repositories"]
        if config.get("github_enabled") and (
            not auth_scope or any(item.get("github_auth_scope") != auth_scope for item in metadata)
        ):
            return False
        return (
            len(metadata) == len(sources)
            and {item["name"] for item in metadata} == set(sources)
            and all(
                item.get("source_signature") == source_signature(sources[item["name"]], config) for item in metadata
            )
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
