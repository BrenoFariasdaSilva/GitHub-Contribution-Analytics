"""End-to-end cold, warm and strict refresh equivalence with mocked HTTP and real Git."""

import argparse
import subprocess
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import yaml

import main
from contribution_analytics import github
from contribution_analytics.git import load_data
from contribution_analytics.http_client import GitHubHTTP
from contribution_analytics.startup_policy import compatible_snapshot


def test_incremental_pipeline(tmp_path, monkeypatch):
    """Reuse complete observations while refreshing mutable state; strict mode fetches REST anew."""
    repo = tmp_path / "source"
    repo.mkdir()
    for args in [
        ("init", "-b", "main"),
        ("config", "user.name", "Alice"),
        ("config", "user.email", "alice@example.test"),
    ]:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    (repo / "sample.py").write_text('def greet():\n    """Return a greeting."""\n    return 1\n')
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "feat: init"], check=True, capture_output=True)
    head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    config = {
        "repositories": {"r": {"path": str(repo), "github": "org/r"}},
        "timezone": "UTC",
        "github_enabled": True,
        "github_deep_enabled": True,
        "github_actions_enabled": True,
        "rework_enabled": True,
        "ownership_enabled": True,
        "code_quality_enabled": True,
        "github_pr_cache_hours": 168,
        "github_transport": "auto",
        "github_graphql_batch_size": 25,
        "github_conditional_requests": True,
        "github_incremental_enabled": True,
        "github_actions_incremental_enabled": True,
        "startup_mode": "stale_while_revalidate",
        "incremental_exports": True,
    }
    settings = tmp_path / "settings.yaml"
    settings.write_text(yaml.safe_dump(config))
    created = (datetime.now(timezone.utc) - timedelta(days=2)).replace(microsecond=0).isoformat()
    merged = (datetime.now(timezone.utc) - timedelta(days=1)).replace(microsecond=0).isoformat()
    issue = {
        "id": 1,
        "number": 1,
        "state": "closed",
        "created_at": created,
        "closed_at": merged,
        "updated_at": merged,
        "user": {"login": "alice"},
        "labels": [{"name": "bug"}],
    }
    pr = {**issue, "id": 2, "number": 2, "merged_at": merged}
    review = {"id": 3, "submitted_at": merged, "state": "APPROVED", "user": {"login": "alice"}}
    run = {
        "id": 4,
        "workflow_id": 1,
        "status": "completed",
        "conclusion": "success",
        "run_attempt": 1,
        "created_at": created,
        "run_started_at": created,
        "updated_at": merged,
    }
    calls = []

    def request(endpoint, *, query=None, headers=None):
        """Model every endpoint used by the configured collectors, including ETag validation."""
        url = urlsplit(endpoint)
        path = url.path
        params = parse_qs(url.query)
        calls.append((path, params, query, headers))
        if query and "query Population" in query:
            is_issue = " issues(" in query
            node = {
                "fullDatabaseId": "1" if is_issue else "2",
                "number": 1 if is_issue else 2,
                "state": "CLOSED" if is_issue else "MERGED",
                "createdAt": created,
                "closedAt": merged,
                "updatedAt": merged,
                "author": {"login": "alice", "__typename": "User"},
            }
            if is_issue:
                node["labels"] = {"totalCount": 1, "pageInfo": {"hasNextPage": False}, "nodes": [{"name": "bug"}]}
            else:
                node["mergedAt"] = merged
            connection = {"totalCount": 1, "nodes": [node], "pageInfo": {"hasNextPage": False}}
            payload = {"data": {"repository": {"issues" if is_issue else "pullRequests": connection}}}
        elif query:
            payload = {
                "data": {
                    "repository": {
                        "p0": {
                            "number": 2,
                            "createdAt": created,
                            "mergedAt": merged,
                            "updatedAt": merged,
                            "additions": 10,
                            "deletions": 2,
                            "mergeCommit": {"oid": head},
                            "reviews": {
                                "totalCount": 1,
                                "pageInfo": {"hasNextPage": False},
                                "nodes": [
                                    {
                                        "id": "review",
                                        "submittedAt": merged,
                                        "state": "APPROVED",
                                        "author": {"login": "alice"},
                                    }
                                ],
                            },
                        }
                    }
                }
            }
        elif path.endswith("/issues"):
            payload = [] if "since" in params else [issue]
        elif path.endswith("/pulls"):
            payload = [pr]
        elif path.endswith("/pulls/2"):
            payload = {"additions": 10, "deletions": 2, "merge_commit_sha": head}
        elif path.endswith("/reviews"):
            payload = [review]
        elif path.endswith("/actions/runs"):
            payload = {"workflow_runs": [run]}
        elif path.endswith("/releases"):
            if headers:
                return SimpleNamespace(status_code=304, links={}, headers={})
            payload = []
        else:
            raise AssertionError(path)
        return SimpleNamespace(status_code=200, json=lambda: payload, links={}, headers={"ETag": '"v1"'})

    def open_http(_transport):
        """Use the production HTTP pagination and conditional cache with a deterministic fixture."""
        client = GitHubHTTP("fixture", github.SCHEDULER)
        monkeypatch.setattr(client, "request", request)
        monkeypatch.setattr(github, "HTTP", client)

    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "github_status", lambda *_: {"state": "available", "reason": "fixture"})
    monkeypatch.setattr(main, "github_cache_scope", lambda: "fixture-scope")
    monkeypatch.setattr(main, "open_http", open_http)
    args = argparse.Namespace(config=str(settings), repo="all", display_name="Fixture", fresh=False)
    main.analyze(args)
    main.export(args)
    cold = load_data(tmp_path / "data" / "processed")
    assert any(query for _, _, query, _ in calls)
    assert compatible_snapshot(tmp_path, main.settings(args), "fixture-scope")
    calls.clear()
    main.analyze(args)
    main.export(args)
    warm = load_data(tmp_path / "data" / "processed")
    assert not any(query or path.endswith("/pulls/2") or path.endswith("/reviews") for path, _, query, _ in calls)
    assert any("since" in params for _, params, _, _ in calls)
    assert any("created" in params for _, params, _, _ in calls)
    assert any(headers for _, _, _, headers in calls)
    calls.clear()
    args.fresh = True
    main.analyze(args)
    main.export(args)
    fresh = load_data(tmp_path / "data" / "processed")
    assert any(path.endswith("/reviews") for path, _, _, _ in calls)
    assert not any(query or headers or "since" in params or "created" in params for _, params, query, headers in calls)
    calls.clear()
    args.optimized = True
    main.analyze(args)
    main.export(args)
    fast = load_data(tmp_path / "data" / "processed")
    assert sum(bool(query and "query Population" in query) for _, _, query, _ in calls) == 2
    assert any(query and "query Analytics" in query for _, _, query, _ in calls)
    assert not any(headers or "since" in params or "created" in params for _, params, _, headers in calls)
    assert not any(path.endswith("/reviews") or path.endswith("/pulls/2") for path, _, _, _ in calls)
    for result in (warm, fresh, fast):
        for first, second in zip(cold[:3], result[:3]):
            pd.testing.assert_frame_equal(first, second)
        a, b = cold[3][0], result[3][0]
        for kind in ("issues", "pulls"):
            assert a["github"][kind]["records"] == b["github"][kind]["records"]
        assert a["actions"]["records"] == b["actions"]["records"]
        for key in ("bugs", "releases"):
            assert a["github_deep"][key] == b["github_deep"][key]
        assert [{k: v for k, v in row.items() if k != "detail_collected_at"} for row in a["github_deep"]["pulls"]] == [
            {k: v for k, v in row.items() if k != "detail_collected_at"} for row in b["github_deep"]["pulls"]
        ]
