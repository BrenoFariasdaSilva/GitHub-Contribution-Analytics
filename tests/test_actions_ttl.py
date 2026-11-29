"""Test actions ttl behavior."""

from contribution_analytics import actions


def test_actions_ttl_preserves_age_and_strict_refresh(tmp_path, monkeypatch):
    """Verify actions ttl preserves age and strict refresh."""
    calls = []
    run = {
        "id": 1,
        "workflow_id": 2,
        "status": "completed",
        "conclusion": "success",
        "run_attempt": 1,
        "created_at": "2024-01-01T00:00:00Z",
        "run_started_at": "2024-01-01T00:01:00Z",
        "updated_at": "2024-01-01T00:02:00Z",
    }
    monkeypatch.setattr(actions, "api_pages", lambda endpoint, **kwargs: calls.append(endpoint) or [run])
    opts = {"database": tmp_path / "cache.sqlite3", "auth_scope": "auth", "incremental": True, "cache_minutes": 5}
    snap = {"repository": "org/r"}
    first = actions.collect_actions(snap, True, **opts)
    warm = actions.collect_actions(snap, True, **opts)
    assert first["records"] == warm["records"] and first["fetched_at"] == warm["fetched_at"]
    assert len(calls) == 1
    actions.collect_actions(snap, True, **opts, fresh=True)
    assert len(calls) == 2
