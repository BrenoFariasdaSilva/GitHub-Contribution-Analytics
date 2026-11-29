"""Command-line interface for local Git contribution analytics."""

from __future__ import annotations

import argparse
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from functools import partial
from pathlib import Path
from time import perf_counter

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from contribution_analytics.actions import collect_actions
from contribution_analytics.advanced_exports import advanced_tables, export_tables, full_history_period
from contribution_analytics.blob_reader import BlobReader, shareable_blobs
from contribution_analytics.branding import resolve_branding
from contribution_analytics.code_quality import collect_quality
from contribution_analytics.comparison import compare_tabs
from contribution_analytics.config import config_path, load_config
from contribution_analytics.correlation import enrich_github
from contribution_analytics.export_cache import code_version, export_group, group_signature
from contribution_analytics.file_classification import classification_signature
from contribution_analytics.git import analyze_repo, current_loc, load_data, save_data
from contribution_analytics.github import (
    close_http,
    collect_github,
    configure_http_cache,
    configure_scheduler,
    github_cache_scope,
    github_status,
    open_http,
    resolve_github,
    scheduler_metrics,
)
from contribution_analytics.metrics import export_all
from contribution_analytics.ownership import collect_ownership
from contribution_analytics.performance import PerformanceRun, recent_performance, repository_weights
from contribution_analytics.project_overlap import project_overlap
from contribution_analytics.repositories import git_available, inspect_cache, resolve_remote
from contribution_analytics.rework import collect_rework
from contribution_analytics.snapshots import exclusive_lock
from contribution_analytics.startup_policy import source_signature
from contribution_analytics.workspaces import repository_tabs, scope_data, tab_export_dir

PERFORMANCE: PerformanceRun | None = None


def settings(args: argparse.Namespace) -> dict[str, object]:
    """Load settings from the requested configuration path."""
    return load_config(config_path(args.config, ROOT))


def branding(args: argparse.Namespace) -> object:
    """Resolve the identity shared by CLI output and generated exports."""
    return resolve_branding(ROOT, getattr(args, "display_name", None), str(settings(args)["display_name"]))


@contextmanager
def timed_stage(progress, label: str, scope: str = ""):
    """Report the active operation and wall time without changing collection results."""
    progress(f"starting {label}")
    started = perf_counter()
    try:
        yield
    except BaseException:
        elapsed = perf_counter() - started
        progress(f"failed/interrupted {label} after {elapsed:.1f}s")
        if PERFORMANCE:
            PERFORMANCE.record("cli", label, elapsed, scope=scope, status="failed")
        raise
    else:
        elapsed = perf_counter() - started
        progress(f"finished {label} in {elapsed:.1f}s")
        if PERFORMANCE:
            PERFORMANCE.record("cli", label, elapsed, scope=scope)


def analyze(args: argparse.Namespace) -> None:
    """Ensure persistent API connections are closed even after interruption."""
    try:
        with exclusive_lock(ROOT / "data" / "cache" / "analysis.lock"):
            analyze_repositories(args)
    finally:
        if PERFORMANCE:
            for stage, value in scheduler_metrics().items():
                PERFORMANCE.record("github", stage, value, unit="count")
        close_http()


def collect_local(name, item, repository, config, cache_key, cache_status, fresh, progress):
    """Collect local Git stages independently of network latency."""
    with timed_stage(progress, "Git history and changed files", scope="repo:" + name):
        repo_commits, repo_files, meta = analyze_repo(
            name,
            repository,
            config,
            cache=ROOT / "data" / "cache" / "history" / f"{cache_key}.json",
            progress=progress,
            fresh=fresh,
        )
    meta["source_signature"] = source_signature(item, config)
    if cache_status:
        meta["cache_status"] = cache_status
    with timed_stage(progress, "current tracked lines of code", scope="repo:" + name):
        repo_loc = current_loc(name, repository, config)
    # Share only immutable objects during this run, never across runs or working-tree LOC.
    reader_context = (
        BlobReader(repository, max_bytes=32 * 1024 * 1024) if shareable_blobs(repository) else nullcontext(None)
    )
    with reader_context as reader:
        with timed_stage(progress, "line provenance and rework", scope="repo:" + name):
            if config["rework_enabled"] and str(cache_status).startswith("stale"):
                meta["rework"] = {
                    "state": "unavailable",
                    "reason": "Remote history is stale; refresh before collecting.",
                }
            else:
                meta["rework"] = collect_rework(
                    repository,
                    config,
                    ROOT / "data" / "rework" / f"{cache_key}.json",
                    progress=progress,
                    fresh=fresh,
                    reader=reader,
                )
        with timed_stage(progress, "code ownership", scope="repo:" + name):
            meta["ownership"] = collect_ownership(
                repository,
                config,
                ROOT / "data" / "ownership" / f"{cache_key}.json",
                progress=progress,
                fresh=fresh,
                reader=reader,
            )
        with timed_stage(progress, "Python static code quality", scope="repo:" + name):
            meta["quality"] = collect_quality(
                repository,
                config,
                progress=progress,
                cache=ROOT / "data" / "cache" / "quality" / f"{cache_key}.json",
                fresh=fresh,
                reader=reader,
            )
    return repo_commits, repo_files, repo_loc, meta


def collect_workflows(name, snapshot, config, cache_key, auth_scope, fresh, progress):
    """Collect retained Actions independently of issue and PR details."""
    with timed_stage(progress, "GitHub Actions", scope="repo:" + name):
        return collect_actions(
            snapshot,
            config["github_enabled"] and config["github_actions_enabled"],
            database=ROOT / "data" / "cache" / "analytics.sqlite3",
            cache_key=cache_key,
            auth_scope=auth_scope,
            incremental=config["github_actions_incremental_enabled"],
            hours=config["github_full_reconcile_hours"],
            fresh=fresh,
            progress=progress,
            cache_minutes=config.get("github_actions_cache_minutes", 0),
        )


def collect_network(name, item, repository, config, cache_key, status, auth_scope, fresh, optimized, progress):
    """Collect GitHub metrics under the shared network scheduler."""
    identity = resolve_github(item, repository) if status["state"] == "available" else None
    meta = {}
    with ThreadPoolExecutor(max_workers=1) as actions_pool:
        action_job = actions_pool.submit(
            collect_workflows, name, {"repository": identity}, config, cache_key, auth_scope, fresh, progress
        )
        with timed_stage(progress, "GitHub issues and pull requests", scope="repo:" + name):
            github_item = {**item, "github": identity or ""}
            meta["github"] = collect_github(
                github_item,
                repository,
                config,
                status,
                database=ROOT / "data" / "cache" / "analytics.sqlite3",
                cache_key=cache_key,
                auth_scope=auth_scope,
                fresh=fresh,
                optimized=optimized and config["github_graphql_batch_size"] > 0,
            )
        for kind in ("issues", "pulls"):
            result = meta["github"][kind]
            detail = f"{len(result['records'])} records" if result["state"] == "available" else result["reason"]
            progress(f"GitHub {kind}: {detail}")
        with timed_stage(progress, "deep GitHub PR details, reviews, bugs and releases", scope="repo:" + name):
            meta["github_deep"] = enrich_github(
                meta["github"],
                config["github_deep_enabled"],
                workers=config["github_workers"],
                progress=progress,
                cache=ROOT / "data" / "cache" / "github-pr" / f"{cache_key}.json",
                cache_hours=config["github_pr_cache_hours"],
                auth_scope=auth_scope,
                database=ROOT / "data" / "cache" / "analytics.sqlite3",
                batch_size=(0 if fresh and not optimized else config["github_graphql_batch_size"]),
                fresh=fresh,
            )
        meta["actions"] = action_job.result()
    return meta


def analyze_repository(
    index: int,
    total: int,
    name: str,
    item: dict,
    config: dict,
    status: dict,
    auth_scope: str | None,
    fresh: bool,
    optimized: bool = False,
    *,
    local_pool=None,
    network_pool=None,
):
    """Collect one isolated repository with its own caches and progress prefix."""
    progress = partial(print, f"[{index}/{total}] {name}:", flush=True)
    started = perf_counter()
    progress("starting repository")
    cache_status = None
    if "url" in item:
        with timed_stage(progress, "remote refresh", scope="repo:" + name):
            repository, cache_status = resolve_remote(name, item["url"], ROOT / "data" / "repositories")
        progress(f"remote {cache_status}")
    else:
        repository = Path(item["path"])
    cache_key = hashlib.sha256(name.encode()).hexdigest()
    local_args = (name, item, repository, config, cache_key, cache_status, fresh, progress)
    network_args = (name, item, repository, config, cache_key, status, auth_scope, fresh, optimized, progress)
    if local_pool is None or network_pool is None:
        repo_commits, repo_files, repo_loc, meta = collect_local(*local_args)
        meta.update(collect_network(*network_args))
    else:
        network_job = network_pool.submit(collect_network, *network_args)
        local_job = local_pool.submit(collect_local, *local_args)
        repo_commits, repo_files, repo_loc, meta = local_job.result()
        meta.update(network_job.result())
    meta["github_auth_scope"] = auth_scope
    progress(
        f"{len(repo_commits)} unique commits, {len(repo_files)} changed-file records; "
        f"finished repository in {perf_counter() - started:.1f}s"
    )
    if PERFORMANCE:
        PERFORMANCE.record("cli", "repository total", perf_counter() - started, scope="repo:" + name)
    return repo_commits, repo_files, repo_loc, meta


def analyze_repositories(args: argparse.Namespace) -> None:
    """Analyze configured repositories and save a local cache."""
    config = settings(args)
    repositories = config["repositories"]
    selected = list(repositories) if args.repo == "all" else [args.repo]
    if unknown := set(selected) - set(repositories):
        raise ValueError(f"Unknown repository: {', '.join(sorted(unknown))}. Available: {', '.join(repositories)}")
    if not git_available():
        raise RuntimeError("Git executable missing; install Git or run make ensure-git")
    commits, files, loc, metadata = [], [], [], []
    configure_scheduler(config["github_global_max_concurrency"])
    with timed_stage(partial(print, flush=True), "GitHub authentication check"):
        status = github_status(config["github_enabled"])
    print(f"GitHub: {status['reason']}", flush=True)
    if status["state"] == "available":
        open_http(config["github_transport"])
    auth_scope = None
    if (
        (config["github_deep_enabled"] and config["github_pr_cache_hours"])
        or config["github_actions_incremental_enabled"]
        or config["github_incremental_enabled"]
        or config["github_conditional_requests"]
        or config["startup_mode"] == "stale_while_revalidate"
    ) and status["state"] == "available":
        with timed_stage(partial(print, flush=True), "GitHub cache authentication scope"):
            auth_scope = github_cache_scope()
        if not auth_scope:
            print("GitHub reusable caches disabled for this run: could not verify authenticated identity.", flush=True)
    configure_http_cache(
        ROOT / "data" / "cache" / "analytics.sqlite3",
        auth_scope,
        config["github_conditional_requests"],
        getattr(args, "fresh", False),
    )
    jobs = [
        (
            index,
            len(selected),
            name,
            repositories[name],
            config,
            status,
            auth_scope,
            getattr(args, "fresh", False),
            getattr(args, "optimized", False),
        )
        for index, name in enumerate(selected, 1)
    ]
    weights = repository_weights(ROOT) if config["performance_history_enabled"] else {}
    scheduled = sorted(jobs, key=lambda job: -weights.get(job[2], 0.0))
    workers = min(config["repository_workers"], len(jobs))
    print(
        f"Analyzing {len(jobs)} repositories with {workers} worker(s); "
        f"global API concurrency {config['github_global_max_concurrency']}",
        flush=True,
    )
    with (
        ThreadPoolExecutor(max_workers=min(workers, 4)) as local_pool,
        ThreadPoolExecutor(max_workers=workers) as network_pool,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        futures = {
            job[2]: pool.submit(analyze_repository, *job, local_pool=local_pool, network_pool=network_pool)
            for job in scheduled
        }
        # Preserve configuration order; no partially assembled dataset is published on failure.
        results = [futures[job[2]].result() for job in jobs]
    for repo_commits, repo_files, repo_loc, meta in results:
        commits.append(repo_commits)
        files.append(repo_files)
        loc.append(repo_loc)
        metadata.append(meta)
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
    with timed_stage(partial(print, flush=True), "saving processed analysis cache"):
        save_data(
            ROOT / "data" / "processed",
            pd.concat(commits, ignore_index=True),
            pd.concat(files, ignore_index=True),
            pd.concat(loc, ignore_index=True),
            metadata,
        )


def export(args: argparse.Namespace) -> None:
    """Allow one report writer at a time, even during background refresh."""
    with exclusive_lock(ROOT / "data" / "cache" / "export.lock"):
        export_reports(args)


def export_reports(args: argparse.Namespace) -> None:
    """Generate public-facing exports from the local analysis cache."""
    commits, files, loc, metadata = load_data(ROOT / "data" / "processed")
    config = settings(args)
    if any(
        (
            item.get("history_scope", "all_refs") != config["history_scope"]
            or item.get(
                "file_classification",
                classification_signature(
                    {"exclude_dirs": config["exclude_dirs"], "exclude_files": config["exclude_files"]}
                ),
            )
            != classification_signature(config)
        )
        for item in metadata
    ):
        raise RuntimeError("History/file scope changed; analyze all repositories before exporting.")
    identity = branding(args)
    paths = []
    tabs = repository_tabs(config)
    start, end = full_history_period(commits, metadata, str(config["timezone"]))
    reuse = config["incremental_exports"] and not getattr(args, "fresh", False)
    version = code_version(ROOT)
    manifests = ROOT / "data" / "cache" / "exports"

    def export_tab(index, tab, repositories, scoped):
        """Write one isolated tab and return its complete report paths."""
        paths = []
        progress = partial(print, f"[Export {index}/{len(tabs)}] {tab}:", flush=True)
        started = perf_counter()
        output = tab_export_dir(ROOT, config, tab)
        key = hashlib.sha256(str(output).encode()).hexdigest()
        signature = group_signature(scoped, version, identity.title, identity.slug, config, str(start), str(end))
        with timed_stage(progress, "standard reports", scope="tab:" + str(tab)):
            paths.extend(
                export_group(
                    output,
                    manifests / f"{key}-standard.json",
                    signature,
                    lambda folder: export_all(
                        ROOT,
                        *scoped,
                        identity,
                        str(config["timezone"]),
                        output_dir=folder,
                        github_enabled=config["github_enabled"],
                        repositories=repositories,
                    ),
                    reuse=reuse,
                    progress=progress,
                )
            )
        with timed_stage(progress, "advanced metrics and reports", scope="tab:" + str(tab)):
            paths.extend(
                export_group(
                    output,
                    manifests / f"{key}-advanced.json",
                    signature,
                    lambda folder: export_tables(folder, advanced_tables(*scoped, repositories, config, start, end)),
                    reuse=reuse,
                    progress=progress,
                )
            )
        progress(f"finished tab in {perf_counter() - started:.1f}s")
        return paths

    jobs = [
        (index, tab, repositories, scope_data(commits, files, loc, metadata, repositories))
        for index, (tab, repositories) in enumerate(tabs.items(), 1)
    ]
    with ThreadPoolExecutor(max_workers=min(2, len(jobs))) as pool:
        futures = [pool.submit(export_tab, *job) for job in jobs]
        for future in futures:
            paths.extend(future.result())
    if "tabs" in config:
        progress = partial(print, flush=True)
        with timed_stage(progress, "cross-project comparison exports"):
            signature = group_signature((commits, files, loc, metadata), version, config, str(start), str(end))
            paths.extend(
                export_group(
                    ROOT / "exports" / "comparison",
                    manifests / "comparison.json",
                    signature,
                    lambda folder: export_tables(
                        folder,
                        {
                            "project_comparison": compare_tabs(
                                tabs,
                                commits,
                                loc,
                                metadata,
                                start,
                                end,
                                False,
                                str(config["timezone"]),
                                rework_enabled=config["rework_enabled"],
                                github_enabled=config["github_enabled"],
                            ),
                            "project_overlap": project_overlap(
                                tabs, commits, metadata, start, end, False, str(config["timezone"])
                            ),
                        },
                    ),
                    reuse=reuse,
                    progress=progress,
                )
            )
    print(f"Available {len(paths)} exports (generated or reused)")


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


def performance_history(args: argparse.Namespace) -> None:
    """Print the most recent locally recorded performance observations."""
    rows = recent_performance(ROOT, args.limit)
    if not rows:
        print("No performance history; enable performance_history_enabled in settings.yaml and run make.")
        return
    frame = pd.DataFrame(rows)
    frame["run_id"] = frame.run_id.str[:8]
    print(frame.to_string(index=False))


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
    analyze_parser.add_argument("--fresh", action="store_true", help="Bypass reusable collector caches")
    analyze_parser.add_argument("--optimized", action="store_true", help="Allow GraphQL during fresh analysis")
    analyze_parser.set_defaults(func=analyze)
    export_parser = actions.add_parser("export", help="Create CSV, JSON, and HTML exports")
    export_parser.add_argument("--all", action="store_true", help="Export all available report formats")
    export_parser.add_argument("--fresh", action="store_true", help="Recompute and rewrite every report")
    export_parser.set_defaults(func=export)
    diagnostics_parser = actions.add_parser("diagnostics", help="Inspect local repositories and remote caches")
    diagnostics_parser.add_argument("--refresh", action="store_true", help="Clone or refresh remote caches")
    diagnostics_parser.set_defaults(func=diagnostics)
    actions.add_parser("test", help="Run tests").set_defaults(func=tests)
    perf_parser = actions.add_parser("performance", help="Read locally persisted performance history")
    perf_parser.add_argument("--limit", type=int, default=100)
    perf_parser.set_defaults(func=performance_history)
    args = parser.parse_args()
    global PERFORMANCE
    if path.is_file() and load_config(path)["performance_history_enabled"]:
        PERFORMANCE = PerformanceRun(ROOT)
    with timed_stage(partial(print, flush=True), args.action):
        args.func(args)


if __name__ == "__main__":
    main()
