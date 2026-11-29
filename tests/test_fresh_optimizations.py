"""Regression tests for uncached collection and bounded parallel work."""

from pathlib import Path


def test_fast_refresh_targets():
    """The optimized refresh remains explicitly uncached and distinct from REST."""
    makefile = (Path(__file__).resolve().parents[1] / "Makefile").read_text()
    assert "scripts/bootstrap.py run --fresh-fast" in makefile
    assert "main.py analyze --repo all --fresh --optimized" in makefile


def test_parallel_workflow_pages(monkeypatch):
    """All numbered pages are collected once without dropping records."""
    from urllib.parse import parse_qs, urlsplit

    from contribution_analytics.http_client import GitHubHTTP

    client = GitHubHTTP("fixture")

    def page(url):
        """Model a stable five-run population with two runs per page."""
        number = int(parse_qs(urlsplit(url).query).get("page", ["1"])[0])
        records = [{"id": i} for i in range(2 * number - 1, min(2 * number + 1, 6))]
        return {"total_count": 5, "workflow_runs": records}, "next" if number < 3 else None

    monkeypatch.setattr(client, "rest", page)
    assert [r["id"] for r in client.workflow_pages("repos/o/r/actions/runs?per_page=2")] == list(range(1, 6))
