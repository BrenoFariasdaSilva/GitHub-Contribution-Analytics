"""Command-line interface for local Git contribution analytics."""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from contribution_analytics.actions import collect_actions
from contribution_analytics.advanced_exports import advanced_tables, export_tables, full_history_period
from contribution_analytics.branding import resolve_branding
from contribution_analytics.code_quality import collect_quality
from contribution_analytics.comparison import compare_tabs
from contribution_analytics.config import config_path, load_config
from contribution_analytics.correlation import enrich_github
from contribution_analytics.file_classification import classification_signature
from contribution_analytics.git import analyze_repo, current_loc, load_data, save_data
from contribution_analytics.github import collect_github, github_status
from contribution_analytics.metrics import export_all
from contribution_analytics.ownership import collect_ownership
from contribution_analytics.repositories import git_available, inspect_cache, resolve_remote
from contribution_analytics.rework import collect_rework
from contribution_analytics.workspaces import repository_tabs, scope_data, tab_export_dir


def settings(args: argparse.Namespace) -> dict[str, object]:
    """Load settings from the requested configuration path."""
    return load_config(config_path(args.config, ROOT))


def branding(args: argparse.Namespace) -> object:
    """Resolve the identity shared by CLI output and generated exports."""
    return resolve_branding(ROOT, getattr(args, "display_name", None), str(settings(args)["display_name"]))


def analyze(args: argparse.Namespace) -> None:
    """Analyze configured repositories and save a local cache."""
    config = settings(args)
    repositories = config["repositories"]
    selected = list(repositories) if args.repo == "all" else [args.repo]
    if unknown := set(selected) - set(repositories):
        raise ValueError(f"Unknown repository: {', '.join(sorted(unknown))}. Available: {', '.join(repositories)}")
    if not git_available():
        raise RuntimeError("Git executable missing; install Git or run make ensure-git")
    commits, files, loc, metadata = [], [], [], []
    status = github_status(config["github_enabled"])
    print(f"GitHub: {status['reason']}")
    for name in selected:
        item = repositories[name]
        cache_status = None
        if "url" in item:
            repository, cache_status = resolve_remote(name, item["url"], ROOT / "data" / "repositories")
            print(f"{name}: remote {cache_status}")
        else:
            repository = Path(item["path"])
        repo_commits, repo_files, meta = analyze_repo(name, repository, config)
        if cache_status:
            meta["cache_status"] = cache_status
        commits.append(repo_commits)
        files.append(repo_files)
        loc.append(current_loc(name, repository, config))
        cache_key = hashlib.sha256(name.encode()).hexdigest()
        if config["rework_enabled"] and str(cache_status).startswith("stale"):
            meta["rework"] = {"state": "unavailable", "reason": "Remote history is stale; refresh before collecting."}
        else:
            meta["rework"] = collect_rework(repository, config, ROOT / "data" / "rework" / f"{cache_key}.json")
        meta["ownership"] = collect_ownership(repository, config, ROOT / "data" / "ownership" / f"{cache_key}.json")
        meta["github"] = collect_github(item, repository, config, status)
        meta["github_deep"] = enrich_github(meta["github"], config["github_deep_enabled"])
        meta["actions"] = collect_actions(meta["github"], config["github_enabled"] and config["github_actions_enabled"])
        meta["quality"] = collect_quality(repository, config)
        metadata.append(meta)
        for kind in ("issues", "pulls"):
            result = meta["github"][kind]
            detail = f"{len(result['records'])} records" if result["state"] == "available" else result["reason"]
            print(f"{name}: GitHub {kind}: {detail}")
        print(f"{name}: {len(repo_commits)} unique commits, {len(repo_files)} changed-file records")
    if args.repo != "all":
        try:
            cached_commits, cached_files, cached_loc, cached_metadata = load_data(ROOT / "data" / "processed")
        except FileNotFoundError:
            cached_commits, cached_files, cached_loc, cached_metadata = (
                pd.DataFrame(),
                pd.DataFrame(),
                pd.DataFrame(),
                [],
            )
        commits.insert(
            0, cached_commits[~cached_commits.repo.isin(selected)] if not cached_commits.empty else cached_commits
        )
        files.insert(0, cached_files[~cached_files.repo.isin(selected)] if not cached_files.empty else cached_files)
        loc.insert(0, cached_loc[~cached_loc.repo.isin(selected)] if not cached_loc.empty else cached_loc)
        metadata = [item for item in cached_metadata if item.get("name") not in selected] + metadata
    save_data(
        ROOT / "data" / "processed",
        pd.concat(commits, ignore_index=True),
        pd.concat(files, ignore_index=True),
        pd.concat(loc, ignore_index=True),
        metadata,
    )


def export(args: argparse.Namespace) -> None:
    """Generate public-facing exports from the local analysis cache."""
    commits, files, loc, metadata = load_data(ROOT / "data" / "processed")
    config = settings(args)
    if any((item.get("history_scope", "all_refs") != config["history_scope"]
        or item.get("file_classification", classification_signature({"exclude_dirs": config["exclude_dirs"],
                    "exclude_files": config["exclude_files"]})) != classification_signature(config))
       for item in metadata):
        raise RuntimeError("History/file scope changed; analyze all repositories before exporting.")
    identity = branding(args)
    paths = []
    tabs = repository_tabs(config)
    start, end = full_history_period(commits, metadata, str(config["timezone"]))
    for tab, repositories in tabs.items():
        scoped = scope_data(commits, files, loc, metadata, repositories)
        paths.extend(
            export_all(
                ROOT, *scoped, identity, str(config["timezone"]), output_dir=tab_export_dir(ROOT, config, tab),
                github_enabled=config["github_enabled"], repositories=repositories,
            )
        )
        tables = advanced_tables(*scoped, repositories, config, start, end)
        paths.extend(export_tables(tab_export_dir(ROOT, config, tab), tables))
    if "tabs" in config:
        comparison = compare_tabs(tabs, commits, loc, metadata, start, end, False, str(config["timezone"]),
                                  rework_enabled=config["rework_enabled"], github_enabled=config["github_enabled"])
        paths.extend(export_tables(ROOT / "exports" / "comparison", {"project_comparison": comparison}))
    print(f"Generated {len(paths)} exports")


def diagnostics(args: argparse.Namespace) -> None:
    """Report local paths and remote cache state, optionally refreshing remotes."""
    config = settings(args)
    if not git_available():
        print("Git executable missing; install Git or run make ensure-git")
        return
    for name, item in config["repositories"].items():
        if "url" in item:
            if getattr(args, "refresh", False):
                try:
                    _, state = resolve_remote(name, item["url"], ROOT / "data" / "repositories")
                except RuntimeError as error:
                    state = str(error)
            else:
                _, state = inspect_cache(name, item["url"], ROOT / "data" / "repositories")
            print(f"{name}: remote URL configured; {state}")
        else:
            repository = Path(item["path"])
            print(
                f"{name}: {'valid local repository' if (repository / '.git').exists() else 'missing local repository'}"
            )
    print(f"GitHub: {github_status(config['github_enabled'])['reason']}")


def tests(_: argparse.Namespace) -> None:
    """Run the project test suite through pytest."""
    import pytest

    raise SystemExit(pytest.main([str(ROOT / "tests")]))


def main() -> None:
    """Parse CLI arguments and dispatch the chosen action."""
    bootstrap = argparse.ArgumentParser(add_help=False)
    bootstrap.add_argument("--config")
    known, _ = bootstrap.parse_known_args()
    path = config_path(known.config, ROOT)
    default_name = str(load_config(path)["display_name"]) if path.is_file() else ""
    parser = argparse.ArgumentParser(
        description=f"{resolve_branding(ROOT, configured_name=default_name).title} local-first analytics"
    )
    parser.add_argument(
        "--config", help="Path to YAML settings; defaults to CONTRIBUTION_ANALYTICS_CONFIG or settings.yaml"
    )
    parser.add_argument("--display-name", help="Override the resolved application display name for this invocation")
    actions = parser.add_subparsers(dest="action", required=True)
    analyze_parser = actions.add_parser("analyze", help="Analyze configured Git repositories")
    analyze_parser.add_argument("--repo", default="all", help="Configured repository name or 'all'")
    analyze_parser.set_defaults(func=analyze)
    export_parser = actions.add_parser("export", help="Create CSV, JSON, and HTML exports")
    export_parser.add_argument("--all", action="store_true", help="Export all available report formats")
    export_parser.set_defaults(func=export)
    diagnostics_parser = actions.add_parser("diagnostics", help="Inspect local repositories and remote caches")
    diagnostics_parser.add_argument("--refresh", action="store_true", help="Clone or refresh remote caches")
    diagnostics_parser.set_defaults(func=diagnostics)
    actions.add_parser("test", help="Run tests").set_defaults(func=tests)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
