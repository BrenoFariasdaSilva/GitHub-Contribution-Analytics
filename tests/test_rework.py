"""Synthetic line provenance and incremental collection tests."""
import os
import subprocess
from datetime import date

from contribution_analytics.rework import collect_rework, epoch_bounds, provenance_data, recent_rework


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


def test_historical_size_and_hotspot(tmp_path):
    """Historical relative churn uses matching pre-period size; rework uses repository-qualified paths."""
    import pandas as pd

    from contribution_analytics.rework import historical_sizes, rework_hotspots

    t = 1735689600
    entry = {"state": "available", "observed_at": t + 10 * 86400,
             "sizes": [{"at": t, "loc": 10}, {"at": t + 86400, "loc": 12}],
             "cohorts": [{"at": t, "lines": 10}, {"at": t + 86400, "lines": 4}],
             "events": [{"at": t + 86400, "origin_at": t, "lines": 2, "path": "src/a.py"}]}
    result = historical_sizes([{"name": "a", "rework": entry}], ["a"], date(2025, 1, 2), date(2025, 1, 3), "UTC")
    assert result.start_loc.iloc[0] == 10 and result.end_loc.iloc[0] == 12
    assert result.relative_churn_start_loc_pct.iloc[0] == 60
    event = pd.DataFrame([{"repo": "a", **entry["events"][0]}])
    assert rework_hotspots(event, date(2025, 1, 2), date(2025, 1, 3), "UTC", 7, "directory").directory.iloc[0] == "src"


def test_epoch_bounds_local_calendar_days():
    """Exclusive midnight follows the local calendar, including daylight-saving changes."""
    for day, hours in [(date(2025, 3, 9), 23), (date(2025, 11, 2), 25)]:
        lower, upper = epoch_bounds(day, day, "America/New_York")
        assert upper - lower == hours * 3600
    lower, upper = epoch_bounds(date(2025, 1, 1), date(2025, 1, 3), "UTC")
    assert upper - lower == 3 * 86400


def test_batched_transitions_match_individual_git_diffs(tmp_path):
    """Root, empty, renamed, and explicit first-parent merge transitions have identical records."""
    from contribution_analytics.rework import changed_blobs, transitions

    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)

    def git(*args):
        """Run a deterministic fixture command."""
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    (repo / "a.py").write_text("one\ntwo\nthree\n")
    commit(repo, "2025-01-01", "root")
    git("checkout", "-b", "side")
    (repo / "new.py").write_text("new\n")
    commit(repo, "2025-01-02", "side")
    git("checkout", "main")
    git("mv", "a.py", "b.py")
    commit(repo, "2025-01-02", "rename")
    git("merge", "--no-ff", "side", "-m", "merge")
    git("commit", "--allow-empty", "-m", "empty")
    history = [line.split() for line in git("log", "--first-parent", "--reverse", "--format=%H %ct").splitlines()]
    expected = []
    parent = None
    for sha, stamp in history:
        expected.append((sha, stamp, list(changed_blobs(repo, sha, parent))))
        parent = sha
    assert [(sha, stamp, list(rows)) for sha, stamp, rows in transitions(repo, history, None, 2)] == expected
