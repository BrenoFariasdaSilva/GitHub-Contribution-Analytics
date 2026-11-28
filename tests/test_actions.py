"""Workflow collection and denominators without network requests."""
from datetime import date
from types import SimpleNamespace

from contribution_analytics import actions


def test_actions_collection(monkeypatch):
    """The latest attempt is retained and cancelled runs do not dilute success rate."""
    def fixture(*args, **kwargs):
        """Return two completed runs with different conclusions."""
        return [dict(id=i, workflow_id=5, status="completed", conclusion=conclusion, run_attempt=i,
                     created_at="2025-01-01T00:00:00Z", run_started_at="2025-01-01T00:01:00Z",
                     updated_at="2025-01-01T00:05:00Z") for i, conclusion in [(1, "success"), (2, "cancelled")]]

    monkeypatch.setattr(actions, "api_pages", fixture)
    entry = actions.collect_actions({"repository": "owner/repo"}, True)
    ctx = SimpleNamespace(metadata=[{"name": "r", "actions": entry}], repositories=["r"], timezone="UTC",
                          start=date(2025, 1, 1), end=date(2025, 1, 2))
    row = actions.action_metrics(ctx).iloc[0]
    assert row.success_pct == 100 and row.rerun_pct == 50
