"""Synthetic line provenance and incremental collection tests."""
import os
import subprocess
from datetime import date

from contribution_analytics.rework import collect_rework, provenance_data, recent_rework


def commit(repo, day, message):
    """Create a deterministic first-parent commit."""
    env = {**os.environ, "GIT_AUTHOR_DATE": day + "T12:00:00Z", "GIT_COMMITTER_DATE": day + "T12:00:00Z"}
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", message], env=env, check=True)


def test_rework_incremental(tmp_path):
    """Track line origins across a rename and modification without replaying an unchanged prefix."""
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
    (repo / "a.py").write_text("one\ntwo\nthree\n")
    commit(repo, "2025-01-01", "init")
    cache = tmp_path / "cache.json"
    config = {"rework_enabled": True, "exclude_dirs": [], "exclude_files": []}
    first = collect_rework(repo, config, cache)
    assert first["state"] == "available" and first["cohorts"][0]["lines"] == 3
    (repo / "a.py").rename(repo / "b.py")
    commit(repo, "2025-01-02", "rename")
    (repo / "b.py").write_text("one\nnew\nthree\n")
    commit(repo, "2025-01-03", "change")
    second = collect_rework(repo, config, cache)
    assert len(second["cohorts"]) == 2 and len(second["events"]) == 1
    events, _, coverage = provenance_data([{"name": "a", "rework": second}], ["a", "missing"])
    result = recent_rework(events, coverage, date(2025, 1, 1), date(2025, 1, 4), "UTC", 7)
    assert result.recent_rework_pct.iloc[0] == 100
    assert collect_rework(repo, config, cache)["events"] == second["events"]


def test_survival_censoring():
    """Only fully observed introductions count, and half-life is not invented for surviving cohorts."""
    import pandas as pd

    from contribution_analytics.survival import half_life, survival_table

    t = 1735689600  # 2025-01-01 UTC
    cohorts = pd.DataFrame([{"repo": "a", "sha": "x", "at": t, "lines": 10},
                            {"repo": "a", "sha": "y", "at": t + 8 * 86400, "lines": 20}])
    events = pd.DataFrame([{"repo": "a", "origin": "x", "origin_at": t, "at": t + 2 * 86400, "lines": 6}])
    coverage = pd.DataFrame([{"repo": "a", "state": "available", "observed_at": t + 10 * 86400}])
    result = survival_table(events, cohorts, coverage, date(2025, 1, 1), date(2025, 1, 10), "UTC", [7])
    assert result.eligible_lines.iloc[0] == 10 and result.survival_pct.iloc[0] == 40
    result = half_life(events, cohorts, coverage, date(2025, 1, 1), date(2025, 1, 10), "UTC", 7)
    assert result.half_life_days.iloc[0] == 2
