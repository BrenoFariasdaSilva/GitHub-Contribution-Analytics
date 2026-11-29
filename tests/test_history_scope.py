"""Synthetic branch history tests."""

import subprocess

from contribution_analytics.git import analyze_repo


def test_history_scope(tmp_path):
    """A divergent local branch belongs to all_refs but not default_branch."""

    def git(*args):
        """Run Git against the fixture."""
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-b", "main")
    git("config", "user.email", "a@example.test")
    git("config", "user.name", "A")
    git("commit", "--allow-empty", "-m", "root")
    git("checkout", "-b", "experiment")
    git("commit", "--allow-empty", "-m", "experiment")
    config = {"exclude_dirs": [], "exclude_files": [], "aliases": {}, "bot_patterns": []}
    assert len(analyze_repo("r", tmp_path, config)[0]) == 2
    config["history_scope"] = "default_branch"
    assert len(analyze_repo("r", tmp_path, config)[0]) == 1
