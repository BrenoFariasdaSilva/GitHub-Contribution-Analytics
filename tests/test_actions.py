"""Workflow collection and denominators without network requests."""

from datetime import UTC, date
from types import SimpleNamespace

from contribution_analytics import actions


def test_actions_collection(monkeypatch):
    """The latest attempt is retained and cancelled runs do not dilute success rate."""

    def fixture(*args, **kwargs):
        """Return two completed runs with different conclusions."""
        return [
            {
                "id": i,
                "workflow_id": 5,
                "status": "completed",
                "conclusion": conclusion,
                "run_attempt": i,
                "created_at": "2025-01-01T00:00:00Z",
                "run_started_at": "2025-01-01T00:01:00Z",
                "updated_at": "2025-01-01T00:05:00Z",
            }
            for i, conclusion in [(1, "success"), (2, "cancelled")]
        ]

    monkeypatch.setattr(actions, "api_pages", fixture)
    entry = actions.collect_actions({"repository": "owner/repo"}, True)
    ctx = SimpleNamespace(
        metadata=[{"name": "r", "actions": entry}],
        repositories=["r"],
        timezone="UTC",
        start=date(2025, 1, 1),
        end=date(2025, 1, 2),
    )
    row = actions.action_metrics(ctx).iloc[0]
    assert row.success_pct == 100 and row.rerun_pct == 50


def test_incremental_actions_replaces_recent_and_keeps_old(tmp_path, monkeypatch):
    """Incremental runs detect recent changes and deletions; old active runs are revalidated."""
    from datetime import datetime, timedelta

    now = datetime.now(UTC)

    def run(run_id, days, status="completed", attempt=1):
        """Construct a retained API run."""
        stamp = (now - timedelta(days=days)).isoformat()
        return {
            "id": run_id,
            "workflow_id": 2,
            "status": status,
            "conclusion": "success",
            "run_attempt": attempt,
            "created_at": stamp,
            "run_started_at": stamp,
            "updated_at": stamp,
        }

    first = [run(1, 60), run(2, 50, "in_progress"), run(3, 1), run(4, 1)]
    calls = []

    def pages(endpoint, **_):
        """Return initial full history or refreshed recent population."""
        calls.append(endpoint)
        return [run(3, 1, attempt=2), run(5, 0)] if "created=" in endpoint else first

    monkeypatch.setattr(actions, "api_pages", pages)
    monkeypatch.setattr(actions, "api_object", lambda _: run(2, 50))
    opts = {"database": tmp_path / "cache.sqlite3", "auth_scope": "scope", "incremental": True}
    snap = {"repository": "org/repo"}
    assert len(actions.collect_actions(snap, True, **opts)["records"]) == 4
    result = actions.collect_actions(snap, True, **opts)
    assert "Incremental" in result["reason"]
    assert {r["id"]: r["attempt"] for r in result["records"]} == {1: 1, 2: 1, 3: 2, 5: 1}
    assert result["records"][1]["status"] == "completed"
    assert len(calls) == 2


def test_saturated_window_splits_before_retrieving_all_pages(monkeypatch):
    """A cap signal partitions the complete window instead of accepting truncated data."""
    from datetime import datetime, timedelta
    from urllib.parse import parse_qs, urlsplit

    from contribution_analytics.http_client import WorkflowWindowSaturatedError

    now = datetime(2025, 1, 2, tzinfo=UTC)
    calls = []

    def pages(endpoint, **kwargs):
        """Return a cap for the original window and complete rows for both halves."""
        bounds = parse_qs(urlsplit(endpoint).query)["created"][0].split("..")
        start, end = map(datetime.fromisoformat, bounds)
        calls.append((start, end))
        if end - start > timedelta(hours=12):
            raise WorkflowWindowSaturatedError("cap")
        return [{"id": int(start.timestamp())}]

    monkeypatch.setattr(actions, "api_pages", pages)
    assert len(actions.action_window("org/repo", now - timedelta(days=1), now)) == 2
    assert len(calls) == 3
