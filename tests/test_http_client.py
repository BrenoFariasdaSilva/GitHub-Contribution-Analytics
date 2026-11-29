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


@pytest.mark.parametrize("status", [401, 403, 404, 500])
def test_http_non_retryable_errors_close_response(status, monkeypatch):
    """Reject permission and ordinary server errors without retrying or retaining a response."""
    from unittest.mock import Mock

    client = GitHubHTTP("fixture")
    response = Mock(status_code=status, headers={}, text="permission denied")
    request = Mock(return_value=response)
    monkeypatch.setattr(client.session(), "request", request)
    with pytest.raises(RuntimeError, match=f"HTTP {status}"):
        client.request("repos/o/r")
    request.assert_called_once()
    response.close.assert_called_once()
    client.close()


def test_http_transient_errors_retry_once(monkeypatch):
    """A transient 503 is closed before one retry and successful data is returned."""
    from unittest.mock import Mock

    from contribution_analytics import http_client

    client = GitHubHTTP("fixture")
    bad = Mock(status_code=503, headers={})
    good = Mock(status_code=200, headers={})
    request = Mock(side_effect=[bad, good])
    monkeypatch.setattr(client.session(), "request", request)
    monkeypatch.setattr(http_client, "sleep", lambda _: None)
    assert client.request("repos/o/r") is good
    assert request.call_count == 2
    bad.close.assert_called_once()
    assert request.call_args.kwargs["allow_redirects"] is False
    client.close()


def test_http_connection_failure_is_bounded(monkeypatch):
    """Connection errors retry exactly once without exposing upstream details."""
    from unittest.mock import Mock

    import requests

    from contribution_analytics import http_client

    client = GitHubHTTP("fixture")
    request = Mock(side_effect=requests.ConnectionError("secret upstream error"))
    monkeypatch.setattr(client.session(), "request", request)
    monkeypatch.setattr(http_client, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="GitHub HTTP connection failed") as error:
        client.request("repos/o/r")
    assert request.call_count == 2
    assert "secret" not in str(error.value)
    client.close()


def test_graphql_rejects_wrong_endpoint(monkeypatch):
    """GraphQL queries cannot be sent to arbitrary REST endpoints."""
    client = GitHubHTTP("fixture")
    monkeypatch.setattr(client, "session", lambda: pytest.fail("Unexpected network access"))
    with pytest.raises(ValueError, match="official API endpoint"):
        client.request("repos/o/r", query="{ viewer { login } }")


def test_unexpected_304_is_not_a_successful_empty_snapshot(monkeypatch):
    """Reject not-modified responses when no compatible local representation exists."""
    client = GitHubHTTP("fixture")
    monkeypatch.setattr(client, "request", lambda *a, **kw: SimpleNamespace(status_code=304))
    with pytest.raises(ValueError, match="Unexpected 304"):
        client.rest("repos/o/r/issues")


def test_pagination_rejects_cycle_and_invalid_payload(monkeypatch):
    """A cycle or malformed page cannot publish a partial issue population."""
    client = GitHubHTTP("fixture")
    endpoint = "https://api.github.com/repos/o/r/issues"
    monkeypatch.setattr(client, "rest", lambda _: ([{"id": 1}], endpoint))
    with pytest.raises(ValueError, match="cycle"):
        client.pages(endpoint)
    monkeypatch.setattr(client, "rest", lambda _: ({"message": "invalid"}, None))
    with pytest.raises(ValueError, match="list page"):
        client.pages(endpoint)
    with pytest.raises(ValueError, match="Unsupported HTTP page projection"):
        client.pages(endpoint, ".unknown")
    monkeypatch.setattr(client, "rest", lambda _: ([], None))
    with pytest.raises(ValueError, match="Expected GitHub API object"):
        client.object(endpoint)
