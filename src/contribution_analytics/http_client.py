"""Authenticated GitHub.com read-only HTTP transport with reusable thread-local sessions."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, local
from time import sleep
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import requests

from contribution_analytics.api_scheduler import APIScheduler
from contribution_analytics.http_validators import projection, validator_store

HOST = "https://api.github.com/"


def safe_url(endpoint: str) -> str:
    """Accept only HTTPS GitHub API destinations, including pagination links."""
    incoming = urlsplit(endpoint)
    url = endpoint if incoming.scheme or incoming.netloc else HOST + endpoint.lstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "api.github.com" or parsed.fragment:
        raise ValueError("Invalid GitHub API destination")
    return url


class WorkflowWindowSaturatedError(ValueError):
    """A filtered workflow range must be split before complete pagination."""


# Compatibility alias for existing callers.
WorkflowWindowSaturated = WorkflowWindowSaturatedError


class GitHubHTTP:
    """Share transport policy while giving each worker its own reusable session."""

    def __init__(self, token: str, scheduler: APIScheduler | None = None):
        """Keep authentication in memory only."""
        self.token = token
        self.scheduler = scheduler or APIScheduler(4)
        self.local = local()
        self.sessions = []
        self.lock = Lock()
        self.database = None
        self.auth_scope = None
        self.fresh = False

    def session(self) -> requests.Session:
        """Reuse connections per worker without sharing mutable sessions."""
        if not hasattr(self.local, "session"):
            session = requests.Session()
            session.auth = self.authenticate
            session.headers.update(
                {
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "contribution-analytics",
                    "X-GitHub-Api-Version": "2022-11-28",
                }
            )
            self.local.session = session
            with self.lock:
                self.sessions.append(session)
        return self.local.session

    def authenticate(self, request):
        """Set the selected gh token explicitly, preventing implicit netrc overrides."""
        request.headers["Authorization"] = "Bearer " + self.token
        return request

    def request(self, endpoint: str, *, query: str | None = None, headers: dict | None = None):
        """Read REST data or execute a read-only GraphQL query; never follow redirects."""
        url = safe_url(endpoint)
        if query is not None and url != HOST + "graphql":
            raise ValueError("GraphQL is only supported at the official API endpoint")
        for attempt in range(2):
            try:
                with self.scheduler.slot():
                    response = self.session().request(
                        "POST" if query is not None else "GET",
                        url,
                        json={"query": query} if query is not None else None,
                        headers=headers,
                        timeout=(10, 60),
                        allow_redirects=False,
                    )
                    limited = self.scheduler.observe(
                        response.status_code, response.headers, response.text if response.status_code == 403 else ""
                    )
            except requests.RequestException:
                if attempt == 0:
                    sleep(1)
                    continue
                raise RuntimeError("GitHub HTTP connection failed") from None
            if response.status_code in (200, 304):
                return response
            code = response.status_code
            response.close()
            if attempt == 0 and (limited or code in (502, 503, 504)):
                if not limited:
                    sleep(1)
                continue
            raise RuntimeError(f"GitHub API unavailable (HTTP {code})")
        raise RuntimeError("GitHub HTTP retry exhausted")

    def rest(self, endpoint: str):
        """Validate each REST representation independently; never trust only page one."""
        url = safe_url(endpoint)
        store = validator_store(self.database, self.auth_scope, url) if self.database and self.auth_scope else None
        entry = (store.read() or {}).get("response", {}) if store and not self.fresh else {}
        headers = {}
        if isinstance(entry, dict) and "payload" in entry and "next" in entry:
            if isinstance(entry.get("etag"), str):
                headers["If-None-Match"] = entry["etag"]
            elif isinstance(entry.get("modified"), str):
                headers["If-Modified-Since"] = entry["modified"]
        response = self.request(url, headers=headers or None)
        if getattr(response, "status_code", 200) == 304:
            if not headers:
                raise ValueError("Unexpected 304 without a compatible response")
            payload = entry["payload"]
            next_link = response.links.get("next", {}).get("url") or entry["next"]
            # A formerly terminal full page can acquire another page without changing its body.
            # Re-fetch it unconditionally when the server has not supplied a new next link.
            items = payload.get("workflow_runs") if isinstance(payload, dict) else payload
            page_size = int(parse_qs(urlsplit(url).query).get("per_page", ["30"])[0])
            if next_link or not isinstance(items, list) or len(items) < page_size:
                return payload, safe_url(next_link) if next_link else None
            response = self.request(url)
            if response.status_code != 200:
                raise ValueError("Could not revalidate terminal full page")
        payload = response.json()
        link = response.links.get("next", {}).get("url")
        next_link = safe_url(link) if link else None
        if store:
            try:
                sanitized = projection(url, payload)
                if sanitized is not None:
                    store.replace(
                        {
                            "response": {
                                "payload": sanitized,
                                "next": next_link,
                                "etag": response.headers.get("ETag"),
                                "modified": response.headers.get("Last-Modified"),
                            }
                        }
                    )
            except (ValueError, KeyError, TypeError, AttributeError):
                pass  # The collector still validates the original uncached response.
        return payload, next_link

    def object(self, endpoint: str) -> dict:
        """Read and validate one REST object."""
        obj, _ = self.rest(endpoint)
        if not isinstance(obj, dict):
            raise ValueError("Expected GitHub API object")
        return obj

    def pages(
        self, endpoint: str, jq: str | None = None, stop: Callable[[list[dict]], bool] | None = None
    ) -> list[dict]:
        """Follow every validated next link and reject incomplete page sequences."""
        rows, visited = [], set()
        url = safe_url(endpoint)
        while url:
            if url in visited:
                raise ValueError("GitHub pagination cycle")
            visited.add(url)
            page, next_link = self.rest(url)
            if jq == ".workflow_runs" and isinstance(page, dict):
                page = page.get("workflow_runs")
            elif jq is not None:
                raise ValueError("Unsupported HTTP page projection")
            if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
                raise ValueError("Expected GitHub API list page")
            rows.extend(page)
            if stop is not None and stop(page):
                break
            url = next_link
        return rows

    def workflow_pages(self, endpoint: str) -> list[dict]:
        """Fetch independent numbered workflow pages; retry sequentially on inconsistent coverage."""
        url = safe_url(endpoint)
        first, following = self.rest(url)
        if not isinstance(first, dict) or not isinstance(first.get("workflow_runs"), list):
            raise ValueError("Invalid workflow page")
        rows = list(first["workflow_runs"])
        total = first.get("total_count")
        if total is None and not following:
            return rows  # The ordinary pagination contract already establishes a terminal page.
        parsed = urlsplit(url)
        query = parse_qs(parsed.query)
        size = int(query.get("per_page", ["100"])[0])
        if type(total) is not int or total < len(rows) or size <= 0:
            return self.pages(endpoint, ".workflow_runs")
        pages = (total + size - 1) // size
        if "created" in query and total >= 1000:
            raise WorkflowWindowSaturatedError("Filtered workflow window exceeds the API result cap")
        if not following and total == len(rows):
            return rows
        if not following or len(rows) != size or pages > 10000:
            return self.pages(endpoint, ".workflow_runs")

        def fetch(number):
            """Read one page without changing shared query parameters."""
            params = {**query, "page": [str(number)]}
            target = urlunsplit(parsed._replace(query=urlencode(params, doseq=True)))
            payload, next_link = self.rest(target)
            if payload.get("total_count") != total or not isinstance(payload.get("workflow_runs"), list):
                raise ValueError("Workflow population changed during pagination")
            expected = min(size, total - (number - 1) * size)
            if len(payload["workflow_runs"]) != expected or bool(next_link) != (number < pages):
                raise ValueError("Incomplete numbered workflow page")
            return payload["workflow_runs"]

        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                for page in pool.map(fetch, range(2, pages + 1)):
                    rows.extend(page)
            if len(rows) != total or len({row["id"] for row in rows}) != total:
                raise ValueError("Incomplete workflow pagination")
            return rows
        except (ValueError, RuntimeError, KeyError, TypeError, AttributeError, OSError):
            return self.pages(endpoint, ".workflow_runs")

    def close(self) -> None:
        """Close all worker sessions after collection completes."""
        for session in self.sessions:
            session.close()
        self.sessions.clear()
