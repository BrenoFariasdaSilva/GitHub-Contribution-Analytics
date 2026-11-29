"""GitHub CLI collection and event analytics tests (no network or credentials)."""

import argparse
import subprocess
from datetime import date
from types import SimpleNamespace

import pytest
import yaml

import main
from contribution_analytics import github
from contribution_analytics.git import load_data

AUTH = {"state": "available", "reason": "authenticated"}


def row(number=1, *, state="open", closed=None, merged=None, login="Alice", bot=False):
    """Build the subset of a REST issue or PR payload consumed by analytics."""
    return {
        "number": number,
        "state": state,
        "created_at": "2025-01-02T02:00:00Z",
        "closed_at": closed,
        "merged_at": merged,
        "user": {"login": login, "type": "Bot" if bot else "User"},
    }


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/Org/Repo.git", "Org/Repo"),
        ("git@github.com:Org/Repo.git", "Org/Repo"),
        ("ssh://git@github.com/Org/Repo", "Org/Repo"),
        ("https://github.com.evil.test/Org/Repo", None),
        ("https://gitlab.com/Org/Repo", None),
        ("https://github.com/Org/Repo/issues", None),
        ("https://github.com/Org/..", None),
        ("file:///tmp/Repo", None),
    ],
)
def test_remote_identity(url, expected):
    """Recognize only GitHub.com repository URLs."""
    assert github.github_from_url(url) == expected


def test_repository_resolution(monkeypatch, tmp_path):
    """Use explicit identity first; do not guess invalid identities or non-GitHub URLs."""
    monkeypatch.setattr(github, "run_git", lambda *a: "git@github.com:Owner/local.git\n")
    assert github.resolve_github({}, tmp_path) == "Owner/local"
    assert github.resolve_github({"url": "https://github.com/Owner/remote.git"}, tmp_path) == "Owner/remote"
    assert github.resolve_github({"github": "Other/explicit"}, tmp_path) == "Other/explicit"
    assert github.resolve_github({"github": "bad?value"}, tmp_path) is None


def test_paginated_rest_and_no_partial_results(monkeypatch):
    """Read consecutive API pages, and reject truncated and failed later pages."""
    seen = []

    def run(*args):
        """Capture exact read-only CLI arguments and return two pages."""
        seen.append(args)
        return SimpleNamespace(returncode=0, stdout='[{"number":1}]\n[{"number":2}]', stderr="")

    monkeypatch.setattr(github, "gh_run", run)
    assert github.api_pages("repos/Org/Repo/issues?state=all&per_page=100") == [{"number": 1}, {"number": 2}]
    assert seen[0][:6] == ("api", "--hostname", "github.com", "--method", "GET", "--paginate")
    monkeypatch.setattr(github, "gh_run", lambda *a: SimpleNamespace(returncode=0, stdout="[] [", stderr=""))
    with pytest.raises(ValueError):
        github.api_pages("endpoint")
    monkeypatch.setattr(
        github, "gh_run", lambda *a: SimpleNamespace(returncode=1, stdout="[]", stderr="HTTP 403 secret")
    )
    with pytest.raises(RuntimeError, match="access denied") as err:
        github.api_pages("endpoint")
    assert "secret" not in str(err.value)


def test_normalization_and_events():
    """PRs do not count as issues; merges and non-merge closures are distinct local-date events."""
    issue = row(1, state="closed", closed="2025-01-04T01:00:00Z")
    pr = {**row(2), "pull_request": {}}
    assert len(github.normalize_records([issue, pr, issue], "issues", [])) == 1
    pulls = [
        row(1, state="closed", closed="2025-01-03T01:00:00Z", merged="2025-01-03T01:00:00Z"),
        row(2, state="closed", closed="2025-01-04T01:00:00Z", login="ci[bot]"),
        row(3),
    ]
    snapshot = {
        "name": "a",
        "github": {
            "pulls": {"state": "available", "reason": "ok", "records": github.normalize_records(pulls, "pulls", [])}
        },
    }
    frame, coverage = github.snapshot_data([snapshot], ["a", "missing"], "pulls")
    assert [c["state"] for c in coverage] == ["available", "unavailable"]
    assert frame.state.tolist() == ["merged", "closed", "open"] and frame.is_bot.tolist() == [False, True, False]
    events = github.github_events(frame, "pulls", "America/Sao_Paulo")
    assert events.event.value_counts().to_dict() == {"Opened": 3, "Closed": 1, "Merged": 1}
    assert events[events.event == "Opened"].date.tolist() == [date(2025, 1, 1)] * 3
    assert events[events.event == "Merged"].date.tolist() == [date(2025, 1, 2)]


def test_collection_independent_failure_and_disabled(monkeypatch, tmp_path):
    """A failure in issues does not erase successful PRs, and disabled mode makes no requests."""

    def pages(endpoint):
        """Simulate a disabled issue tracker and an accessible PR list."""
        if "/issues?" in endpoint:
            raise RuntimeError("GitHub endpoint disabled")
        return []

    monkeypatch.setattr(github, "api_pages", pages)
    result = github.collect_github({"github": "Org/Repo"}, tmp_path, {}, AUTH)
    assert result["issues"]["state"] == "unavailable" and result["pulls"]["state"] == "available"
    assert result["pulls"]["records"] == []
    monkeypatch.setattr(github, "api_pages", lambda *a: pytest.fail("unexpected API call"))
    result = github.collect_github({}, tmp_path, {}, github.github_status(False))
    assert result["issues"]["state"] == result["pulls"]["state"] == "disabled"
    frame, coverage = github.snapshot_data([], ["a"], "issues", False)
    assert frame.empty and coverage[0]["state"] == "disabled"


def test_auth_status_handles_missing_and_old_cli(monkeypatch):
    """Missing CLI and invalid auth are distinguishable from working older CLI versions."""
    monkeypatch.setattr(github, "gh_executable", lambda _: None)
    assert github.github_status()["state"] == "unavailable"
    monkeypatch.setattr(github, "gh_executable", lambda _: "gh")
    results = iter(
        [SimpleNamespace(returncode=1, stderr="unknown flag: --active"), SimpleNamespace(returncode=0, stderr="secret")]
    )
    monkeypatch.setattr(github, "gh_run", lambda *a: next(results))
    assert github.github_status()["state"] == "available"


def test_cli_partial_analysis_retains_other_repositories(tmp_path, monkeypatch):
    """Integration: actual local Git history plus mocked API snapshots survive partial reanalysis."""
    settings = tmp_path / "settings.yaml"
    repos = {}
    for name in ("one", "two"):
        repo = tmp_path / name
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "user.name=Tester",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "--allow-empty",
                "-qm",
                "initial",
            ],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(repo), "remote", "add", "origin", f"https://github.com/Org/{name}.git"], check=True
        )
        repos[name] = {"repositories": {name: {"path": str(repo)}}}
    settings.write_text(yaml.safe_dump({"tabs": repos}), encoding="utf-8")
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "github_status", lambda *_: AUTH)
    monkeypatch.setattr(github, "api_pages", lambda *_: [row()])
    args = argparse.Namespace(config=str(settings), repo="all", display_name="Analytics")
    main.analyze(args)
    args.repo = "one"
    monkeypatch.setattr(github, "api_pages", lambda *_: [])
    main.analyze(args)
    *_, metadata = load_data(tmp_path / "data" / "processed")
    assert len(github.snapshot_data(metadata, ["two"], "issues")[0]) == 1
    assert github.snapshot_data(metadata, ["one"], "issues")[0].empty
    assert len(github.snapshot_data(metadata, ["two"], "pulls")[0]) == 1


def test_event_filters_do_not_confuse_opening_and_closure_dates():
    """Date filtering is per event, authors use login, and bots are excluded independently."""
    records = github.normalize_records(
        [
            row(1, state="closed", closed="2025-01-04T00:00:00Z", login="alice"),
            row(2, state="closed", closed="2025-01-04T00:00:00Z", login="automation", bot=True),
        ],
        "issues",
        [],
    )
    metadata = [{"name": "repo", "github": {"issues": {"state": "available", "reason": "ok", "records": records}}}]
    frame, coverage = github.snapshot_data(metadata, ["repo"], "issues")
    events = github.filter_events(frame, "issues", "UTC", date(2025, 1, 4), date(2025, 1, 4), humans_only=True)
    assert events.event.tolist() == ["Closed"] and events.author.tolist() == ["alice"]
    assert github.filter_events(frame, "issues", "UTC", date(2025, 1, 4), date(2025, 1, 4), authors=["bob"]).empty
    assert github.snapshot_summary(frame, coverage, "issues")["closed"] == 2
    assert github.snapshot_summary(frame.iloc[:0], [{"state": "unavailable"}], "issues")["closed"] is None


@pytest.mark.parametrize("spaced_interpreter", [False, True])
def test_real_subprocess_collection_with_fake_gh(tmp_path, monkeypatch, spaced_interpreter):
    """Exercise the actual subprocess path, authenticated collection, and multi-page JSON decoding."""
    import os
    import shlex
    import sys

    if os.name == "nt":
        pytest.skip("POSIX executable fixture; Windows command selection tested separately")
    interpreter = sys.executable
    if spaced_interpreter:
        # Exercise a real executable path containing spaces and a shell quote.
        interpreter_path = tmp_path / "Python's path with spaces" / "python"
        interpreter_path.parent.mkdir()
        interpreter_path.symlink_to(sys.executable)
        interpreter = str(interpreter_path)
    executable = tmp_path / "gh"
    payload = tmp_path / "fake gh payload.py"
    script = """import json, os, sys
assert os.environ["GH_PROMPT_DISABLED"] == "1"
assert "GH_DEBUG" not in os.environ
args = sys.argv[1:]
if args[:2] == ["auth", "status"]:
    sys.exit(0)
assert args[:6] == ["api", "--hostname", "github.com", "--method", "GET", "--paginate"]
assert args[6].endswith("?state=all&per_page=100")
for n in [1, 2]:
    print(json.dumps([{"number": n, "state": "open", "created_at": "2025-01-01T00:00:00Z",
                       "closed_at": None, "merged_at": None, "user": {"login": "alice"}}]))
"""
    payload.write_text(script, encoding="utf-8")
    # Kernel shebang parsing cannot quote an interpreter path containing spaces.
    # A POSIX shell wrapper preserves the chosen interpreter and every argument.
    executable.write_text(
        f'#!/bin/sh\nexec {shlex.quote(interpreter)} {shlex.quote(str(payload))} "$@"\n',
        encoding="utf-8",
    )
    executable.chmod(0o755)
    monkeypatch.setattr(github, "gh_executable", lambda _: str(executable))
    monkeypatch.setenv("GH_DEBUG", "api")
    status = github.github_status()
    assert status["state"] == "available"
    snapshot = github.collect_github({"github": "Org/Repo"}, tmp_path, {}, status)
    assert len(snapshot["issues"]["records"]) == len(snapshot["pulls"]["records"]) == 2


def test_incremental_snapshots(tmp_path, monkeypatch):
    """Merge updates without dropping history, and bypass the cache on strict full refresh."""
    first = {**row(1), "id": 100, "updated_at": "2025-01-02T00:00:00Z"}
    second = {**row(2), "id": 101, "updated_at": "2025-01-02T00:00:00Z"}
    updated = {**first, "state": "closed", "closed_at": "2025-01-03T00:00:00Z", "updated_at": "2025-01-03T00:00:00Z"}
    calls = []

    def pages(endpoint):
        """Provide full initial populations and a subsequent changed issue."""
        calls.append(endpoint)
        return [updated] if "since=" in endpoint else [first, second]

    monkeypatch.setattr(github, "api_pages", pages)
    monkeypatch.setattr(github, "changed_pulls", lambda *_: [updated])
    opts = {"database": tmp_path / "cache.sqlite3", "auth_scope": "scope"}
    config = {"github_incremental_enabled": True}
    args = ({"github": "Org/Repo"}, tmp_path, config, AUTH)
    initial = github.collect_github(*args, **opts)
    assert len(initial["issues"]["records"]) == 2
    result = github.collect_github(*args, **opts)
    for kind in ("issues", "pulls"):
        assert [r["state"] for r in result[kind]["records"]] == ["closed", "open"]
        assert "Incremental" in result[kind]["reason"]
    assert len(calls) == 3
    result = github.collect_github(*args, **opts, fresh=True)
    assert all(r["state"] == "open" for r in result["issues"]["records"])


def test_parallel_repository_results_match_serial(tmp_path, monkeypatch):
    """Concurrent repository jobs retain deterministic population and configuration order."""
    repos = {}
    for name in ("a", "b", "c"):
        repo = tmp_path / name
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "user.name=Tester",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "--allow-empty",
                "-qm",
                "initial",
            ],
            check=True,
        )
        repos[name] = {"path": str(repo)}
    settings = tmp_path / "settings.yaml"
    config = {"repositories": repos, "github_enabled": False}
    monkeypatch.setattr(main, "ROOT", tmp_path)
    args = argparse.Namespace(config=str(settings), repo="all")
    settings.write_text(yaml.safe_dump(config), encoding="utf-8")
    main.analyze(args)
    serial = load_data(tmp_path / "data" / "processed")
    settings.write_text(yaml.safe_dump({**config, "repository_workers": 3}), encoding="utf-8")
    main.analyze(args)
    parallel = load_data(tmp_path / "data" / "processed")
    for expected, actual in zip(serial[:3], parallel[:3], strict=True):
        assert expected.equals(actual)
    assert [r["name"] for r in serial[3]] == [r["name"] for r in parallel[3]] == list(repos)


def test_optimized_population_retries_rest_on_graphql_error(tmp_path, monkeypatch):
    """Incomplete GraphQL data falls back to the complete REST population."""
    from contribution_analytics import github
    from contribution_analytics.synchronization import SyncCache

    def incomplete(*args):
        """Simulate an inaccessible or incomplete GraphQL connection."""
        raise ValueError("missing page")

    monkeypatch.setattr(github, "graphql_population", incomplete)
    monkeypatch.setattr(github, "api_pages", lambda *_: [])
    cache = SyncCache(None, "issues", "org/repo", None, 168, enabled=False, fresh=True)
    result = github.synchronize_kind("org/repo", "issues", [], cache, optimized=True)
    assert result["state"] == "available" and result["records"] == [] and result["reason"] == "Complete API snapshot."


def test_http_transport_scope_and_cleanup(monkeypatch, tmp_path):
    """Scope conditional caches to the authenticated identity and close superseded sessions."""
    from unittest.mock import Mock

    monkeypatch.setattr(github, "HTTP", None)
    monkeypatch.setattr(github, "gh_run", lambda *a: SimpleNamespace(returncode=0, stdout="test-token\n"))
    github.open_http("http")
    client = github.HTTP
    assert client is not None
    monkeypatch.setattr(client, "object", lambda _: {"id": 123})
    scope = github.github_cache_scope()
    assert scope and len(scope) == 64 and "test-token" not in scope
    github.configure_http_cache(tmp_path / "cache.sqlite3", scope, True, True)
    assert client.database == tmp_path / "cache.sqlite3"
    assert client.auth_scope == scope and client.fresh
    monkeypatch.setattr(client, "object", lambda _: {"id": True})
    assert github.github_cache_scope() is None
    close = Mock()
    monkeypatch.setattr(client, "close", close)
    github.open_http("cli")
    close.assert_called_once()
    assert github.HTTP is None


def test_http_transport_fallback_never_retains_credentials(monkeypatch, capsys):
    """An unavailable token falls back to CLI without revealing the subprocess error."""
    from unittest.mock import Mock

    monkeypatch.setattr(github, "HTTP", None)
    monkeypatch.setattr(github, "gh_run", Mock(side_effect=OSError("secret-token")))
    github.open_http("auto")
    assert github.HTTP is None
    assert github.github_cache_scope() is None
    text = capsys.readouterr().out
    assert "using GitHub CLI" in text
    assert "secret-token" not in text


@pytest.mark.parametrize("payload", [[], {"errors": [{"message": "failed"}]}, {"data": None}])
def test_graphql_rejects_incomplete_response(monkeypatch, payload):
    """Do not expose partial GraphQL populations as successful results."""
    import json

    monkeypatch.setattr(github, "HTTP", None)
    monkeypatch.setattr(github, "gh_run", lambda *a: SimpleNamespace(returncode=0, stdout=json.dumps(payload)))
    with pytest.raises(ValueError, match="Incomplete GitHub GraphQL response"):
        github.graphql("query { viewer { login } }")


def test_graphql_rate_limit_notifies_scheduler(monkeypatch):
    """A GraphQL rate-limit response must defer all transport workers."""
    from unittest.mock import Mock

    monkeypatch.setattr(github, "HTTP", None)
    scheduler = Mock()
    monkeypatch.setattr(github, "SCHEDULER", scheduler)
    monkeypatch.setattr(
        github,
        "gh_run",
        lambda *a: SimpleNamespace(returncode=0, stdout='{"errors": [{"type": "RATE_LIMITED"}]}'),
    )
    with pytest.raises(ValueError, match="Incomplete GitHub GraphQL response"):
        github.graphql("query { viewer { login } }")
    scheduler.defer.assert_called_once_with(60)
