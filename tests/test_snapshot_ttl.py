"""Test snapshot ttl behavior."""

from datetime import datetime, timedelta, timezone

from contribution_analytics import github
from contribution_analytics.synchronization import SyncCache


def test_snapshot_reuse_preserves_original_timestamp_and_fresh_bypasses(tmp_path, monkeypatch):
    """Verify snapshot reuse preserves original timestamp and fresh bypasses."""
    calls = []
    stamp = datetime.now(timezone.utc).isoformat()
    row = {
        "number": 1,
        "id": 1,
        "state": "open",
        "created_at": stamp,
        "closed_at": None,
        "updated_at": stamp,
        "user": {"login": "a"},
        "labels": [],
    }
    monkeypatch.setattr(github, "api_pages", lambda endpoint: calls.append(endpoint) or [row])

    def cache(fresh=False):
        """Create cache."""
        return SyncCache(tmp_path / "cache.sqlite3", "issues:r", "org/r", "auth", 168, enabled=True, fresh=fresh)

    first = github.synchronize_kind("org/r", "issues", [], cache(), cache_minutes=5)
    warm = github.synchronize_kind("org/r", "issues", [], cache(), cache_minutes=5)
    assert len(calls) == 1 and first["fetched_at"] == warm["fetched_at"]
    assert first["records"] == warm["records"]
    old = cache()
    old.now += timedelta(minutes=6)
    assert old.recent(5) is None
    github.synchronize_kind("org/r", "issues", [], cache(True), cache_minutes=5)
    assert len(calls) == 2
