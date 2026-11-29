"""Test backlog forecast behavior."""

from datetime import date
from types import SimpleNamespace

from contribution_analytics.backlog_forecast import backlog_forecast


def test_backlog_forecast_uses_complete_weeks():
    """Verify backlog forecast uses complete weeks."""
    record = {"created_at": "2024-01-01T12:00:00Z", "closed_at": None, "state": "open", "is_bot": False}
    ctx = SimpleNamespace(
        repositories=["r"],
        timezone="UTC",
        humans_only=False,
        start=date(2024, 1, 1),
        end=date(2024, 2, 26),
        metadata=[
            {
                "name": "r",
                "github": {"fetched_at": "2024-02-26T10:00:00Z", "issues": {"state": "available", "records": [record]}},
            }
        ],
    )
    result = backlog_forecast(ctx)
    assert len(result) == 4 and result.baseline_backlog.eq(1).all()
    assert result.weekly_net.eq(0.125).all()
    ctx.start = date(2024, 2, 1)
    assert backlog_forecast(ctx).empty
