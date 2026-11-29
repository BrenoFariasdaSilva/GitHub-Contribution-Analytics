"""Test bounded-freshness PR reuse without accessing GitHub or credentials."""

from datetime import datetime, timedelta, timezone

from contribution_analytics import correlation
from contribution_analytics.pr_cache import PullCache


def snapshot():
    """Build the freshly observed merged PR list used to validate cache entries."""
    return {
        "repository": "org/repo",
        "pulls": {
            "state": "available",
            "records": [
                {
                    "id": 10 + n,
                    "number": n,
                    "state": "merged",
                    "created_at": "2024-12-31T00:00:00Z",
                    "merged_at": "2025-01-01T00:00:00Z",
                    "updated_at": "2025-01-01T00:00:00Z",
                }
                for n in (1, 2)
            ],
        },
    }


def test_reuse_new_and_updated_prs(tmp_path, monkeypatch):
    """Reuse only unchanged complete PRs, refetch changed/new PRs, and refresh labels/releases."""
    calls = []

    def details(endpoint):
        """Record calls to individual PR objects."""
        calls.append(endpoint)
        return {"additions": 10, "deletions": 2}

    def pages(endpoint):
        """Record all paginated requests without requiring live GitHub."""
        calls.append(endpoint)
        return []

    monkeypatch.setattr(correlation, "api_object", details)
    monkeypatch.setattr(correlation, "api_pages", pages)
    config = dict(cache=tmp_path / "pulls.json", cache_hours=72, auth_scope="account-token")
    first = correlation.enrich_github(snapshot(), True, **config)
    assert len(calls) == 6
    calls.clear()
    second = correlation.enrich_github(snapshot(), True, **config)
    assert len(calls) == 2  # Fresh bug labels and releases, no individual PR calls.
    assert first["pulls"] == second["pulls"]
    assert second["coverage"][0]["cached"] == 2
    changed = snapshot()
    changed["pulls"]["records"][1]["updated_at"] = "2025-02-01T00:00:00Z"
    calls.clear()
    correlation.enrich_github(changed, True, **config)
    assert len(calls) == 4 and any("pulls/2" in call for call in calls)
    calls.clear()
    correlation.enrich_github(changed, True, **config, fresh=True)
    assert len(calls) == 6
    calls.clear()
    correlation.enrich_github(changed, True, **{**config, "auth_scope": "different-token"})
    assert len(calls) == 6


def test_expiry_and_partial_results(tmp_path):
    """A cache entry expires by actual collection time and never stores failed observations."""
    path = tmp_path / "cache.json"
    pr = snapshot()["pulls"]["records"][0]
    now = datetime.now(timezone.utc)
    cache = PullCache(path, "repo/name", "auth", 1)
    row = {
        "additions": 2,
        "deletions": 1,
        "review_state": "available",
        "reviewer_logins": [],
        "detail_collected_at": (now - timedelta(hours=2)).isoformat(),
    }
    cache.put(pr, row)
    cache.save()
    cache = PullCache(path, "repo/name", "auth", 1)
    assert cache.get(pr, now) is None
    cache.put(pr, {**row, "review_state": "unavailable", "detail_collected_at": now.isoformat()})
    cache.save()
    assert PullCache(path, "repo/name", "auth", 1).get(pr, now) is None


def test_checkpoint_preserves_unvisited_entries(tmp_path):
    """Interrupted enrichment keeps earlier observations and reports misses."""
    path = tmp_path / "pulls.json"
    first, second = snapshot()["pulls"]["records"]
    now = datetime.now(timezone.utc)
    row = {
        "additions": 2,
        "deletions": 1,
        "review_state": "available",
        "reviewer_logins": [],
        "detail_collected_at": now.isoformat(),
    }
    cache = PullCache(path, "repo/name", "auth", 1)
    assert cache.get(first, now) is None
    assert cache.misses["no compatible entry"] == 1
    cache.put(first, row)
    assert cache.checkpoint()
    cache = PullCache(path, "repo/name", "auth", 1)
    cache.put(second, row)
    assert cache.checkpoint()
    cache = PullCache(path, "repo/name", "auth", 1)
    assert cache.get(first, now) == row
    assert cache.get(second, now) == row


def test_sqlite_dirty_checkpoints_and_final_prune(tmp_path):
    """Dirty checkpoint batches preserve earlier PRs and final publication removes obsolete entries."""
    first, second = snapshot()["pulls"]["records"]
    path, database = tmp_path / "pulls.json", tmp_path / "cache.sqlite3"
    row = {
        "additions": 2,
        "deletions": 1,
        "review_state": "available",
        "reviewer_logins": [],
        "detail_collected_at": datetime.now(timezone.utc).isoformat(),
    }
    cache = PullCache(path, "org/repo", "auth", 168, database=database)
    cache.put(first, row)
    assert cache.checkpoint()
    cache.put(second, row)
    assert cache.checkpoint()
    reopened = PullCache(path, "org/repo", "auth", 168, database=database)
    assert reopened.get(first, datetime.now(timezone.utc)) == row
    assert reopened.get(second, datetime.now(timezone.utc)) == row
    cache = PullCache(path, "org/repo", "auth", 168, database=database, fresh=True)
    cache.put(second, row)
    assert cache.save()
    assert PullCache(path, "org/repo", "auth", 168, database=database).get(first, datetime.now(timezone.utc)) is None
