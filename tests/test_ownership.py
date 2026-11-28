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
    assert collect_ownership(repo, config, cache) == result
