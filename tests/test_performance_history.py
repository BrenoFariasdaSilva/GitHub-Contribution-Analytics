"""Verify local performance history, shared run IDs and once-only page timing."""

from contribution_analytics.performance import PerformanceRun, recent_performance


def test_persistent_performance(tmp_path, monkeypatch):
    """Independent recorders append to the same run without duplicating first-page timing."""
    monkeypatch.setenv("CONTRIBUTION_ANALYTICS_RUN_ID", "fixture-run")
    first = PerformanceRun(tmp_path)
    second = PerformanceRun(tmp_path)
    first.record("cli", "analysis", 2.5, scope="repo:r")
    second.record("startup", "first page", 3.1, once=True)
    first.record("startup", "first page", 99, once=True)
    rows = recent_performance(tmp_path)
    assert len(rows) == 2
    assert rows[0]["value"] == 3.1 and rows[1]["scope"] == "repo:r"
    assert {r["run_id"] for r in rows} == {"fixture-run"}
