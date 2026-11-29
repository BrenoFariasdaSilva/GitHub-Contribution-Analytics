"""Exercise HTTP connection reuse and pagination without network access."""
from types import SimpleNamespace

import pytest

from contribution_analytics.http_client import GitHubHTTP, safe_url


def test_pagination_and_session_reuse(monkeypatch):
    """Every page is consumed, using one session in a single worker."""
    client = GitHubHTTP("fixture")
    responses = iter([SimpleNamespace(json=lambda: [{"id": 1}],
                                      links={"next": {"url": "https://api.github.com/a?page=2"}}),
                      SimpleNamespace(json=lambda: [{"id": 2}], links={})])
    monkeypatch.setattr(client, "request", lambda *a, **kw: next(responses))
    assert client.session() is client.session()
    assert client.pages("a") == [{"id": 1}, {"id": 2}]
    client.close()
    with pytest.raises(ValueError):
        safe_url("https://example.com/a")
