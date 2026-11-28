"""Synthetic committed attribution tests."""
import subprocess

from contribution_analytics.ownership import collect_ownership


def test_committed_ownership(tmp_path):
    """Uncommitted changes are not attributed and repeated collection reuses the snapshot."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in [("init", "-b", "main"), ("config", "user.name", "Ada"),
                 ("config", "user.email", "ada@example.test")]:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    path = repo / "source.py"
    path.write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, capture_output=True)
    path.write_text("x = 2\ny = 3\n", encoding="utf-8")
    config = dict(ownership_enabled=True, aliases={}, exclude_dirs=[], exclude_files=[])
    cache = tmp_path / "ownership.json"
    result = collect_ownership(repo, config, cache)
    assert result["state"] == "available"
    assert result["records"] == [{"path": "source.py", "contributor": "Ada", "lines": 1}]
    repeated = collect_ownership(repo, config, cache)
    assert repeated["records"] == result["records"]
    if cache.exists():
        assert repeated == result


def test_incremental_blame_linear_history_and_merge(tmp_path, monkeypatch):
    """Reuse untouched paths on linear extensions, but recompute after merges or reverts of path content."""
    from contribution_analytics import ownership
    from contribution_analytics.history_cache import git_policy

    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        """Run fixture Git commands without writing outside the fixture."""
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    git("init", "-b", "main")
    git("config", "user.name", "Ada")
    git("config", "user.email", "ada@example.test")
    (repo / "a.py").write_text("a = 1\n")
    (repo / "b.py").write_text("b = 1\n")
    git("add", ".")
    git("commit", "-m", "initial")
    config = dict(ownership_enabled=True, aliases={}, exclude_dirs=[], exclude_files=[])
    cache = tmp_path / "cache.json"
    if not git_policy(repo, ownership.run_git):
        import pytest

        pytest.skip("Git does not expose its effective policy paths")
    calls = []
    original = ownership.blame_counts

    def counted(repo, head, path, aliases):
        """Count blame subprocesses, retaining the original result."""
        calls.append(path)
        return original(repo, head, path, aliases)

    monkeypatch.setattr(ownership, "blame_counts", counted)
    assert collect_ownership(repo, config, cache)["state"] == "available"
    assert sorted(calls) == ["a.py", "b.py"]
    calls.clear()
    (repo / "a.py").write_text("a = 2\n")
    git("add", ".")
    git("commit", "-m", "change a")
    incremental = collect_ownership(repo, config, cache)
    assert calls == ["a.py"]
    calls.clear()
    assert incremental["records"] == collect_ownership(repo, config, cache, fresh=True)["records"]
    assert sorted(calls) == ["a.py", "b.py"]
    calls.clear()
    git("checkout", "-b", "side")
    git("commit", "--allow-empty", "-m", "side")
    git("checkout", "main")
    git("merge", "--no-ff", "side", "-m", "merge")
    assert collect_ownership(repo, config, cache)["state"] == "available"
    assert sorted(calls) == ["a.py", "b.py"]
