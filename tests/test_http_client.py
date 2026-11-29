"""Exercise HTTP connection reuse and pagination without network access."""

from types import SimpleNamespace

import pytest

from contribution_analytics.http_client import GitHubHTTP, safe_url


def test_pagination_and_session_reuse(monkeypatch):
    """Every page is consumed, using one session in a single worker."""
    client = GitHubHTTP("fixture")
    responses = iter(
        [
            SimpleNamespace(json=lambda: [{"id": 1}], links={"next": {"url": "https://api.github.com/a?page=2"}}),
            SimpleNamespace(json=lambda: [{"id": 2}], links={}),
        ]
    )
    monkeypatch.setattr(client, "request", lambda *a, **kw: next(responses))
    assert client.session() is client.session()
    assert client.pages("a") == [{"id": 1}, {"id": 2}]
    client.close()
    with pytest.raises(ValueError):
        safe_url("https://example.com/a")


def test_conditional_pages_and_private_projection(tmp_path, monkeypatch):
    """A 304 reuses only sanitized fields, and a full terminal page is rechecked."""
    client = GitHubHTTP("fixture")
    client.database = tmp_path / "cache.sqlite3"
    client.auth_scope = "scope"
    endpoint = "repos/org/repo/issues?per_page=1"
    item = {"id": 1, "number": 1, "body": "private body", "title": "private title"}
    responses = iter(
        [
            SimpleNamespace(status_code=200, json=lambda: [item], links={}, headers={"ETag": '"abc"'}),
            SimpleNamespace(status_code=304, links={}, headers={}),
            SimpleNamespace(
                status_code=200,
                json=lambda: [item],
                links={"next": {"url": "https://api.github.com/repos/org/repo/issues?per_page=1&page=2"}},
                headers={"ETag": '"abc"'},
            ),
            SimpleNamespace(status_code=200, json=lambda: [{"id": 2, "number": 2}], links={}, headers={}),
        ]
    )
    calls = []

    def request(url, **kwargs):
        """Record conditional headers before yielding the fixture response."""
        calls.append((url, kwargs))
        return next(responses)

    monkeypatch.setattr(client, "request", request)
    assert len(client.pages(endpoint)) == 1
    assert len(client.pages(endpoint)) == 2
    assert calls[1][1]["headers"] == {"If-None-Match": '"abc"'}
    assert not calls[2][1]
    assert b"private body" not in client.database.read_bytes()


def test_parallel_workflow_duplicate_falls_back(monkeypatch):
    """Changed populations cannot be published as successful parallel pagination."""
    client = GitHubHTTP("fixture")
    monkeypatch.setattr(client, "rest", lambda _: ({"total_count": 2, "workflow_runs": [{"id": 1}]}, "next"))
    expected = [{"id": 1}, {"id": 2}]
    monkeypatch.setattr(client, "pages", lambda *a: expected)
    assert client.workflow_pages("repos/o/r/actions/runs?per_page=1") == expected


@pytest.mark.parametrize("url", ["http://api.github.com/a", "file:///etc/passwd", "//example.com/a"])
def test_reject_unsafe_api_destinations(url):
    """Do not reinterpret non-HTTPS absolute URLs as relative API endpoints."""
    with pytest.raises(ValueError, match="destination"):
        safe_url(url)
