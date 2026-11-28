"""AST quality metrics separate nested functions."""
from contribution_analytics.code_quality import python_complexity


def test_nested_complexity():
    """Branches in nested functions are attributed only to the nested function."""
    rows = python_complexity("def outer(x):\n    if x and x > 1:\n        pass\n"
                             "    def inner(y):\n        if y:\n            pass\n")
    assert {row["function"]: row["complexity"] for row in rows} == {"outer": 3, "inner": 2}


def test_quality_blob_cache(tmp_path, monkeypatch):
    """Reparse only changed committed content, including rename and deletion semantics."""
    import subprocess

    from contribution_analytics import code_quality

    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        """Run a fixture Git command."""
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    git("init", "-b", "main")
    git("config", "user.name", "Ada")
    git("config", "user.email", "ada@example.test")
    (repo / "a.py").write_text("def a():\n    return 1\n")
    (repo / "b.py").write_text("def b():\n    return 2\n")
    git("add", ".")
    git("commit", "-m", "root")
    config = dict(code_quality_enabled=True, exclude_dirs=[], exclude_files=[])
    cache = tmp_path / "quality.json"
    original = code_quality.python_complexity
    calls = []

    def measured(text):
        """Count AST parsing calls while preserving the reference calculation."""
        calls.append(text)
        return original(text)

    monkeypatch.setattr(code_quality, "python_complexity", measured)
    first = code_quality.collect_quality(repo, config, cache=cache)
    assert len(calls) == 2 and first["parsed_files"] == 2
    calls.clear()
    warm = code_quality.collect_quality(repo, config, cache=cache)
    assert warm["records"] == first["records"] and not calls
    git("mv", "a.py", "renamed.py")
    (repo / "b.py").write_text("def b(x):\n    if x:\n        return 3\n")
    git("add", ".")
    git("commit", "-m", "rename and edit")
    result = code_quality.collect_quality(repo, config, cache=cache)
    assert len(calls) == 1
    assert result["records"] == code_quality.collect_quality(repo, config, fresh=True)["records"]
