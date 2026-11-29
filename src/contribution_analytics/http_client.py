"""Authenticated GitHub.com read-only HTTP transport with reusable thread-local sessions."""
from __future__ import annotations

from collections.abc import Callable
from threading import Lock, local
from urllib.parse import urlsplit

import requests

HOST = "https://api.github.com/"


def safe_url(endpoint: str) -> str:
    """Accept only HTTPS GitHub API destinations, including pagination links."""
    url = endpoint if endpoint.startswith("https://") else HOST + endpoint.lstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "api.github.com" or parsed.fragment:
        raise ValueError("Invalid GitHub API destination")
    return url


class GitHubHTTP:
    """Share transport policy while giving each worker its own reusable session."""

    def __init__(self, token: str):
        """Keep authentication in memory only."""
        self.token = token
        self.local = local()
        self.sessions = []
        self.lock = Lock()

    def session(self) -> requests.Session:
        """Reuse connections per worker without sharing mutable sessions."""
        if not hasattr(self.local, "session"):
            session = requests.Session()
            session.headers.update({"Authorization": "Bearer " + self.token,
                                    "Accept": "application/vnd.github+json", "User-Agent": "contribution-analytics",
                                    "X-GitHub-Api-Version": "2022-11-28"})
            self.local.session = session
            with self.lock:
                self.sessions.append(session)
        return self.local.session

    def request(self, endpoint: str, *, query: str | None = None, headers: dict | None = None):
        """Read REST data or execute a read-only GraphQL query; never follow redirects."""
        url = safe_url(endpoint)
        if query is not None and url != HOST + "graphql":
            raise ValueError("GraphQL is only supported at the official API endpoint")
        try:
            response = self.session().request("POST" if query is not None else "GET", url,
                                              json={"query": query} if query is not None else None,
                                              headers=headers, timeout=(10, 60), allow_redirects=False)
        except requests.RequestException:
            raise RuntimeError("GitHub HTTP connection failed") from None
        if response.status_code not in (200, 304):
            raise RuntimeError(f"GitHub API unavailable (HTTP {response.status_code})")
        return response

    def object(self, endpoint: str) -> dict:
        """Read and validate one REST object."""
        obj = self.request(endpoint).json()
        if not isinstance(obj, dict):
            raise ValueError("Expected GitHub API object")
        return obj

    def pages(self, endpoint: str, jq: str | None = None,
              stop: Callable[[list[dict]], bool] | None = None) -> list[dict]:
        """Follow every validated next link and reject incomplete page sequences."""
        rows, visited = [], set()
        url = safe_url(endpoint)
        while url:
            if url in visited:
                raise ValueError("GitHub pagination cycle")
            visited.add(url)
            response = self.request(url)
            page = response.json()
            if jq == ".workflow_runs" and isinstance(page, dict):
                page = page.get("workflow_runs")
            elif jq is not None:
                raise ValueError("Unsupported HTTP page projection")
            if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
                raise ValueError("Expected GitHub API list page")
            rows.extend(page)
            if stop is not None and stop(page):
                break
            link = response.links.get("next", {}).get("url")
            url = safe_url(link) if link else None
        return rows

    def close(self) -> None:
        """Close all worker sessions after collection completes."""
        for session in self.sessions:
            session.close()
        self.sessions.clear()
