"""Real Git regression tests for incremental numstat and current reachability."""

import subprocess

import pandas as pd
import pytest

from contribution_analytics.git import analyze_repo


def git(repo, *args):
    """Run Git in an isolated fixture without modifying the application repo."""
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


@pytest.mark.parametrize("scope", ["all_refs", "head", "default_branch", "first_parent"])
def test_incremental_history(tmp_path, scope):
    """Cold, warm, appended, renamed and rewritten histories match a full computation."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Ada")
    git(repo, "config", "user.email", "ada@example.test")
    path = repo / "file.py"
    path.write_text("a = 1\nb = 2\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "feat: first")
    config = {"history_scope": scope, "exclude_dirs": [], "exclude_files": [], "aliases": {}, "bot_patterns": []}
    cache = tmp_path / "numstat.json"
    messages = []

    def compare():
        """Assert every commit and file observation matches the uncached reference."""
        cold = analyze_repo("repo", repo, config)
        warm = analyze_repo("repo", repo, config, cache=cache, progress=messages.append)
        for a, b in zip(cold[:2], warm[:2], strict=True):
            pd.testing.assert_frame_equal(a, b)

    compare()
    compare()
    git(repo, "mv", "file.py", "renamed.py")
    (repo / "renamed.py").write_text("a = 1\nb = 2\nc = 3\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "feat: rename")
    compare()
    git(repo, "checkout", "-b", "extra")
    git(repo, "commit", "--allow-empty", "-m", "chore: branch")
    compare()
    git(repo, "checkout", "main")
    git(repo, "branch", "-D", "extra")
    git(repo, "reset", "--hard", "HEAD^")
    compare()
    # Attribute changes can change old diff interpretations; invalidate the numstat cache.
    (repo / ".gitattributes").write_text("*.py -diff\n")
    compare()
    if cache.exists():  # Older Git without attribute-location introspection uses full scans.
        assert any("cached" in message and "new" in message for message in messages)
        cache.write_text("not json")
        compare()
