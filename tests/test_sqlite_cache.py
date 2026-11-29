"""Verify versioned SQLite namespaces and migration of compatible PR records."""

from datetime import datetime, timezone

from contribution_analytics.pr_cache import PullCache
from contribution_analytics.sqlite_cache import SQLiteCache


def test_namespaces(tmp_path):
    """Updates replace only their namespace and never reuse another signature."""
    path = tmp_path / "cache.sqlite3"
    first = SQLiteCache(path, "a", "v1")
    other = SQLiteCache(path, "b", "v1")
    assert first.replace({"1": {"count": 2}})
    assert other.replace({"2": {"count": 3}})
    assert first.read() == {"1": {"count": 2}}
    assert SQLiteCache(path, "a", "v2").read() is None
    assert first.replace({"3": 4})
    assert first.read() == {"3": 4}
    assert other.read() == {"2": {"count": 3}}


def test_pr_migration(tmp_path):
    """A legacy successful cache entry is reusable after migration to SQLite."""
    path = tmp_path / "pulls.json"
    db = tmp_path / "cache.sqlite3"
    now = datetime.now(timezone.utc)
    pr = {"id": 2, "number": 1, "created_at": "a", "merged_at": "b", "updated_at": "c"}
    row = {
        "additions": 2,
        "deletions": 1,
        "review_state": "available",
        "reviewer_logins": [],
        "detail_collected_at": now.isoformat(),
    }
    cache = PullCache(path, "org/repo", "auth", 24)
    cache.put(pr, row)
    assert cache.save()
    cache = PullCache(path, "org/repo", "auth", 24, database=db)
    assert cache.get(pr, now) == row
    assert cache.save()
    path.unlink()
    assert PullCache(path, "org/repo", "auth", 24, database=db).get(pr, now) == row
