"""Regression tests for uncached collection and bounded parallel work."""

from pathlib import Path


def test_fast_refresh_targets():
    """The optimized refresh remains explicitly uncached and distinct from REST."""
    makefile = (Path(__file__).resolve().parents[1] / "Makefile").read_text()
    assert "scripts/bootstrap.py run --fresh-fast" in makefile
    assert "main.py analyze --repo all --fresh --optimized" in makefile


def test_parallel_workflow_pages(monkeypatch):
    """All numbered pages are collected once without dropping records."""
    from urllib.parse import parse_qs, urlsplit

    from contribution_analytics.http_client import GitHubHTTP

    client = GitHubHTTP("fixture")

    def page(url):
        """Model a stable five-run population with two runs per page."""
        number = int(parse_qs(urlsplit(url).query).get("page", ["1"])[0])
        records = [{"id": i} for i in range(2 * number - 1, min(2 * number + 1, 6))]
        return {"total_count": 5, "workflow_runs": records}, "next" if number < 3 else None

    monkeypatch.setattr(client, "rest", page)
    assert [r["id"] for r in client.workflow_pages("repos/o/r/actions/runs?per_page=2")] == list(range(1, 6))


def test_separate_collectors_overlap(tmp_path, monkeypatch):
    """The network collector can begin while local collection is still active."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    import main

    started = Event()

    def local(*args):
        """Wait for network work before completing local collection."""
        assert started.wait(2)
        return [], [], [], {}

    def network(*args):
        """Signal independent network collection."""
        started.set()
        return {"github": {}}

    monkeypatch.setattr(main, "collect_local", local)
    monkeypatch.setattr(main, "collect_network", network)
    with ThreadPoolExecutor(1) as cpu, ThreadPoolExecutor(1) as io:
        result = main.analyze_repository(
            1, 1, "r", {"path": str(tmp_path)}, {}, {}, None, True, local_pool=cpu, network_pool=io
        )
    assert result[3]["github"] == {}


def test_repository_weights(tmp_path):
    """Scheduling reads latest timings without changing repository data."""
    from contribution_analytics.performance import PerformanceRun, repository_weights

    run = PerformanceRun(tmp_path)
    run.record("cli", "repository total", 5, scope="repo:a")
    run.record("cli", "repository total", 20, scope="repo:b")
    run.record("cli", "repository total", 10, scope="repo:a")
    assert repository_weights(tmp_path) == {"a": 10, "b": 20}


def test_workflows_overlap_pr_collection(tmp_path, monkeypatch):
    """Independent workflow collection begins before the PR snapshot finishes."""
    from threading import Event

    import main

    started = Event()

    def workflows(*args):
        """Signal workflow collection."""
        started.set()
        return {"state": "available"}

    def github(*args, **kwargs):
        """Wait for the independent collector and return empty snapshots."""
        assert started.wait(2)
        return {kind: {"records": [], "state": "available"} for kind in ("issues", "pulls")}

    monkeypatch.setattr(main, "collect_workflows", workflows)
    monkeypatch.setattr(main, "collect_github", github)
    monkeypatch.setattr(main, "enrich_github", lambda *a, **kw: {})
    config = {
        "github_deep_enabled": True,
        "github_workers": 4,
        "github_pr_cache_hours": 168,
        "github_graphql_batch_size": 25,
    }
    result = main.collect_network(
        "r", {}, tmp_path, config, "key", {"state": "disabled"}, None, True, False, lambda _: None
    )
    assert result["actions"]["state"] == "available"


def test_adaptive_batch_reduces_failed_query(monkeypatch):
    """An oversized batch retries smaller without losing a PR."""
    from contribution_analytics import correlation

    prs = [
        {"number": i, "state": "merged", "created_at": "2025-01-01T00:00:00Z", "merged_at": "2025-01-02T00:00:00Z"}
        for i in range(1, 5)
    ]
    sizes = []

    def collect(identity, batch):
        """Reject large queries, accept small ones."""
        sizes.append(len(batch))
        return (
            {
                i: {
                    **correlation.pr_row(pr),
                    "additions": 1,
                    "review_state": "available",
                    "detail_collected_at": "2025-01-02T00:00:00Z",
                }
                for i, pr in batch
            }
            if len(batch) <= 2
            else {}
        )

    monkeypatch.setattr(correlation, "collect_batch", collect)
    monkeypatch.setattr(correlation, "api_pages", lambda *a, **kw: [])
    snapshot = {
        "repository": "o/r",
        "pulls": {"state": "available", "records": prs},
        "issues": {"state": "available", "records": []},
    }
    result = correlation.enrich_github(snapshot, True, batch_size=4)
    assert sizes[:2] == [4, 2]
    assert [r["number"] for r in result["pulls"]] == [1, 2, 3, 4]


def test_parallel_pr_observations(monkeypatch):
    """Independent detail and review requests overlap without losing partial coverage."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from contribution_analytics import correlation

    ready = Event()

    def detail(_):
        """Wait until review collection is running."""
        assert ready.wait(2)
        return {"additions": 1, "deletions": 0, "merge_commit_sha": "sha"}

    def reviews(_):
        """Signal concurrent review retrieval."""
        ready.set()
        return []

    monkeypatch.setattr(correlation, "api_object", detail)
    monkeypatch.setattr(correlation, "api_pages", reviews)
    pr = {"number": 1, "created_at": "2025-01-01T00:00:00Z", "merged_at": "2025-01-02T00:00:00Z"}
    with ThreadPoolExecutor(2) as pool:
        result = correlation.collect_pr("o/r", pr, pool)
    assert result["additions"] == 1 and result["review_state"] == "available"


def test_adaptive_scheduler_never_exceeds_ceiling():
    """Throttling reduces concurrency and successful responses restore it gradually."""
    from contribution_analytics.api_scheduler import APIScheduler

    scheduler = APIScheduler(4)
    scheduler.defer(1)
    assert scheduler.capacity == 2
    scheduler.blocked_until = 0
    for _ in range(40):
        scheduler.observe(200, {})
    assert scheduler.capacity == scheduler.limit == 4


def test_graphql_population_preserves_rest_fields(monkeypatch):
    """Complete GraphQL issue data normalizes with the same bug and author semantics."""
    from contribution_analytics import github

    stamp = "2025-01-01T00:00:00Z"
    node = {
        "fullDatabaseId": "4294967299",
        "number": 1,
        "state": "OPEN",
        "createdAt": stamp,
        "closedAt": None,
        "updatedAt": stamp,
        "author": {"login": "alice", "__typename": "User"},
        "labels": {"totalCount": 1, "pageInfo": {"hasNextPage": False}, "nodes": [{"name": "Bug"}]},
    }
    connection = {"totalCount": 1, "nodes": [node], "pageInfo": {"hasNextPage": False}}
    monkeypatch.setattr(github, "graphql", lambda _: {"repository": {"issues": connection}})
    result = github.normalize_records(github.graphql_population("o/r", "issues"), "issues", [])
    assert result[0]["id"] == 4294967299 and result[0]["bug_label"] and not result[0]["is_bot"]


def test_incremental_blame_matches_porcelain(tmp_path, monkeypatch):
    """Real Git range attribution matches the line-by-line reference."""
    import subprocess

    from contribution_analytics import ownership
    from contribution_analytics.ownership import blame_counts, porcelain_counts

    for args in [("init",), ("config", "user.name", "Alice"), ("config", "user.email", "alice@example.test")]:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)
    source = tmp_path / "sample.txt"
    source.write_text("one\ntwo\nthree\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "first"], check=True, capture_output=True)
    source.write_text("one\nnew\nthree\n")
    subprocess.run(
        ["git", "-C", str(tmp_path), "-c", "user.name=Bob", "commit", "-am", "second"], check=True, capture_output=True
    )
    expected = porcelain_counts(tmp_path, "HEAD", source.name, {})

    def unexpected(*args):
        """Fail if the optimized parser silently uses its fallback."""
        raise AssertionError("unexpected fallback")

    monkeypatch.setattr(ownership, "porcelain_counts", unexpected)
    assert blame_counts(tmp_path, "HEAD", source.name, {}) == expected


def test_blob_cache_is_bounded_and_scoped(tmp_path):
    """Blob bytes are reused only inside a reader and released when it closes."""
    import subprocess

    from contribution_analytics.blob_reader import BlobReader

    subprocess.run(["git", "-C", str(tmp_path), "init"], check=True, capture_output=True)
    oid = (
        subprocess.check_output(["git", "-C", str(tmp_path), "hash-object", "-w", "--stdin"], input=b"hello")
        .decode()
        .strip()
    )
    with BlobReader(tmp_path, max_bytes=5) as reader:
        assert reader.read(oid) == b"hello"
        assert reader.read(oid) == b"hello" and reader.bytes_used == 5
    assert reader.bytes_used == 0 and not reader.cached


def test_sqlite_checkpoint_merge_preserves_namespace(tmp_path):
    """Incremental checkpoints preserve previous keys and reject incompatible identities."""
    from contribution_analytics.sqlite_cache import SQLiteCache

    store = SQLiteCache(tmp_path / "cache.sqlite3", "pull:r", "one")
    assert store.replace({"a": 1}) and store.merge({"b": 2})
    assert store.read() == {"a": 1, "b": 2}
    assert not SQLiteCache(store.path, "pull:r", "two").merge({"c": 3})
    assert store.read() == {"a": 1, "b": 2}


def test_parallel_tab_paths_are_isolated(tmp_path):
    """Even similar tab names resolve to independent export directories."""
    from contribution_analytics.workspaces import tab_export_dir

    config = {"tabs": {"a/b": {}, "a-b": {}}}
    assert tab_export_dir(tmp_path, config, "a/b") != tab_export_dir(tmp_path, config, "a-b")


def test_compact_snapshot_round_trip(tmp_path):
    """Compact metadata and parallel CSV writes preserve the legacy readable schema."""
    import pandas as pd

    from contribution_analytics.git import load_data, save_data
    from contribution_analytics.snapshots import snapshot_path

    frame = pd.DataFrame({"repo": ["r"], "count": [1]})
    metadata = [{"name": "r", "records": [{"value": 1}]}]
    save_data(tmp_path, frame, frame, frame, metadata)
    result = load_data(tmp_path)
    for actual in result[:3]:
        pd.testing.assert_frame_equal(frame, actual)
    assert result[3] == metadata
    assert "\n" not in (snapshot_path(tmp_path) / "metadata.json").read_text()
