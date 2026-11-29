"""Read-only GitHub.com issue and pull request snapshots through GitHub CLI."""

# Security boundary: Use the selected local gh executable and explicit argument vectors for read-only collection.

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

import pandas as pd

from contribution_analytics.api_scheduler import APIScheduler
from contribution_analytics.calendar_dates import calendar_mask
from contribution_analytics.gh_executable import gh_executable
from contribution_analytics.git import run_git
from contribution_analytics.http_client import GitHubHTTP
from contribution_analytics.synchronization import SyncCache

ROOT = Path(__file__).resolve().parents[2]

REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+\Z")
HTTP: GitHubHTTP | None = None
SCHEDULER = APIScheduler(4)
KINDS = ("issues", "pulls")
COLUMNS = ["repo", "number", "author", "is_bot", "state", "created_at", "closed_at", "merged_at"]


def valid_repository(value: Any) -> bool:
    """Accept only an unambiguous GitHub.com owner/repository identifier."""
    return isinstance(value, str) and bool(REPOSITORY.fullmatch(value)) and value.split("/")[1] not in {".", ".."}


def github_from_url(url: str) -> str | None:
    """Extract a GitHub.com identifier from HTTPS, SSH or SCP-style Git remotes."""
    url = url.strip()
    match = re.fullmatch(r"git@github\.com:(.+)", url, re.IGNORECASE)
    if match:
        path = match.group(1)
    else:
        try:
            parts = urlsplit(url)
            if parts.scheme not in {"https", "ssh", "git"} or parts.hostname != "github.com":
                return None
            if parts.query or parts.fragment:
                return None
            path = parts.path.removeprefix("/")
        except ValueError:
            return None
    path = path.rstrip("/").removesuffix(".git")
    return path if valid_repository(path) else None


def resolve_github(item: dict[str, Any], repository: Path) -> str | None:
    """Prefer explicit metadata, then configured URL, then the local origin; never guess names."""
    if item.get("github") is not None:
        return item["github"] if valid_repository(item["github"]) else None
    if "url" in item:
        return github_from_url(item["url"])
    try:
        return github_from_url(run_git(repository, "remote", "get-url", "origin"))
    except (RuntimeError, OSError):
        return None


def scheduler_metrics() -> dict[str, int]:
    """Report the process-wide request scheduler counters without sensitive response data."""
    return SCHEDULER.metrics()


def configure_scheduler(limit: int) -> None:
    """Install one request budget before starting repository workers."""
    global SCHEDULER
    SCHEDULER = APIScheduler(limit)


def gh_run(*args: str) -> subprocess.CompletedProcess[str]:
    """Execute gh without prompts, debug traces, shell interpolation or credential output."""
    env = os.environ.copy()
    env.pop("GH_DEBUG", None)
    env.update(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", GH_NO_EXTENSION_UPDATE_NOTIFIER="1")
    with SCHEDULER.slot():
        result = subprocess.run(  # noqa: S603
            [gh_executable(ROOT) or "gh", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
            timeout=600,
        )
        if result.returncode and ("rate limit" in result.stderr.lower() or "http 429" in result.stderr.lower()):
            SCHEDULER.defer(60)
        elif result.returncode == 0:
            SCHEDULER.succeeded()
        return result


def github_status(enabled: bool = True) -> dict[str, str]:
    """Check CLI availability and authentication without printing token-bearing output."""
    if not enabled:
        return {"state": "disabled", "reason": "GitHub collection disabled in settings.yaml."}
    if not gh_executable(ROOT):
        return {"state": "unavailable", "reason": "GitHub CLI missing; run make install-gh."}
    try:
        result = gh_run("auth", "status", "--hostname", "github.com", "--active")
        # Older gh versions do not implement --active. The basic command is a safe fallback.
        if result.returncode and "unknown flag" in result.stderr and "--active" in result.stderr:
            result = gh_run("auth", "status", "--hostname", "github.com")
        if result.returncode == 0:
            return {"state": "available", "reason": "GitHub CLI authenticated."}
    except (OSError, subprocess.TimeoutExpired, RuntimeError):
        return {"state": "unavailable", "reason": "GitHub CLI authentication check failed."}
    return {"state": "unavailable", "reason": "GitHub authentication unavailable; run make gh-login."}


def github_cache_scope() -> str | None:
    """Bind optional PR cache reuse to the active authenticated token without storing it."""
    try:
        if HTTP is not None:
            account_id = HTTP.object("user").get("id")
            if type(account_id) is not int:
                return None
            return hashlib.sha256((str(account_id) + "\0" + HTTP.token).encode()).hexdigest()
        account = gh_run("api", "--hostname", "github.com", "--method", "GET", "user", "--jq", ".id")
        token = gh_run("auth", "token", "--hostname", "github.com")
        if account.returncode or token.returncode or not account.stdout.strip().isdigit() or not token.stdout.strip():
            return None
        # Only a one-way digest is used as cache namespace; never persist or print the token.
        return hashlib.sha256((account.stdout.strip() + "\0" + token.stdout.strip()).encode()).hexdigest()
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
        return None


def open_http(transport: str) -> None:
    """Resolve credentials once from gh, with an explicit CLI fallback if unavailable."""
    global HTTP
    close_http()
    if transport == "cli":
        return
    try:
        result = gh_run("auth", "token", "--hostname", "github.com")
        if not result.returncode and result.stdout.strip():
            HTTP = GitHubHTTP(result.stdout.strip(), SCHEDULER)
    except (OSError, subprocess.SubprocessError, RuntimeError):
        pass
    if HTTP is None:
        print("Persistent GitHub HTTP unavailable; using GitHub CLI.", flush=True)


def configure_http_cache(database: Path, auth_scope: str | None, enabled: bool, fresh: bool) -> None:
    """Enable conditional requests only with a verified authenticated scope."""
    if HTTP is not None and enabled and auth_scope:
        HTTP.database = database
        HTTP.auth_scope = auth_scope
        HTTP.fresh = fresh


def close_http() -> None:
    """Dispose credentials and persistent sessions after the collection run."""
    global HTTP
    if HTTP is not None:
        HTTP.close()
        HTTP = None


def graphql(query: str) -> dict:
    """Execute a read-only GraphQL query, rejecting partial responses and errors."""
    if not query.startswith("query "):
        raise ValueError("Only read-only GraphQL queries are supported")
    if HTTP is not None:
        payload = HTTP.request("graphql", query=query).json()
    else:
        response = gh_run("api", "--hostname", "github.com", "graphql", "-f", "query=" + query)
        if response.returncode:
            raise RuntimeError("GitHub GraphQL request failed")
        payload = json.loads(response.stdout)
    if isinstance(payload, dict) and any(
        isinstance(error, dict) and error.get("type") == "RATE_LIMITED" for error in payload.get("errors", [])
    ):
        SCHEDULER.defer(60)
    if not isinstance(payload, dict) or payload.get("errors") or not isinstance(payload.get("data"), dict):
        raise ValueError("Incomplete GitHub GraphQL response")
    return payload["data"]


def api_object(endpoint: str) -> dict:
    """Fetch a REST object through the selected transport."""
    if HTTP is not None:
        return HTTP.object(endpoint)
    result = gh_run("api", "--hostname", "github.com", "--method", "GET", endpoint)
    if result.returncode:
        raise RuntimeError("GitHub detail unavailable")
    obj = json.loads(result.stdout)
    if not isinstance(obj, dict):
        raise ValueError("Expected GitHub object")
    return obj


def api_pages(endpoint: str, *, jq: str | None = None) -> list[dict[str, Any]]:
    """Fetch every REST page; reject errors and malformed or truncated responses in full."""
    if HTTP is not None:
        if jq == ".workflow_runs":
            return HTTP.workflow_pages(endpoint)
        return HTTP.pages(endpoint, jq)
    options = ["--jq", jq] if jq else []
    result = gh_run("api", "--hostname", "github.com", "--method", "GET", "--paginate", *options, endpoint)
    if result.returncode:
        # Do not expose raw stderr (URLs, private data or credentials may be present).
        stderr = result.stderr.lower()
        if "rate limit" in stderr or "http 429" in stderr:
            raise RuntimeError("GitHub API rate limit reached; retry later.")
        if "http 404" in stderr or "http 403" in stderr or "http 401" in stderr:
            raise RuntimeError("GitHub API access denied or repository not found; check identity and permissions.")
        if "http 410" in stderr:
            raise RuntimeError("GitHub endpoint disabled or unavailable for this repository.")
        raise RuntimeError("GitHub API request failed; check connection and repository access.")
    # Without --slurp, gh emits consecutive JSON arrays (compatible with older CLI versions).
    decoder = json.JSONDecoder()
    content = result.stdout.strip()
    if not content:
        raise ValueError("Empty API response")
    rows = []
    while content:
        page, end = decoder.raw_decode(content)
        if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
            raise ValueError("Expected API list page")
        rows.extend(page)
        content = content[end:].lstrip()
    return rows


def timestamp(value: Any, *, required: bool = False) -> str | None:
    """Validate API timestamps and normalize to UTC; never infer missing dates."""
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise ValueError("Invalid API timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Missing timestamp timezone")
    return parsed.astimezone(UTC).isoformat()


def normalize_records(rows: list[dict[str, Any]], kind: str, patterns: list[str]) -> list[dict[str, Any]]:
    """Keep minimal metrics fields; exclude PRs from issues and deduplicate by number."""
    records = {}
    for row in rows:
        if kind == "issues" and "pull_request" in row:
            continue
        number = row["number"]
        if type(number) is not int or number <= 0 or row["state"] not in {"open", "closed"}:
            raise ValueError("Invalid GitHub record")
        user = row.get("user") or {}
        author = user.get("login") or "Unknown"
        if not isinstance(author, str):
            raise ValueError("Invalid author")
        merged = timestamp(row["merged_at"]) if kind == "pulls" else None
        closed = timestamp(row["closed_at"])
        created = timestamp(row["created_at"], required=True)
        if (merged and row["state"] != "closed") or (row["state"] == "closed" and not closed):
            raise ValueError("Inconsistent GitHub record state")
        state = "merged" if merged else row["state"]
        bot = (
            user.get("type") == "Bot"
            or author.lower().endswith("[bot]")
            or any(pattern.lower() in author.lower() for pattern in patterns if pattern)
        )
        records[number] = {
            "number": number,
            "author": author,
            "is_bot": bot,
            "state": state,
            "created_at": created,
            "closed_at": closed,
            "merged_at": merged,
        }
        if (
            kind == "issues"
            and isinstance(row.get("labels"), list)
            and all(isinstance(label, dict) and isinstance(label.get("name"), str) for label in row["labels"])
        ):
            records[number]["bug_label"] = any(label["name"].casefold() == "bug" for label in row["labels"])
        if type(row.get("id")) is int and row.get("updated_at"):
            records[number].update(id=row["id"], updated_at=timestamp(row["updated_at"], required=True))
    return [records[number] for number in sorted(records)]


def valid_sync_rows(records: list[dict]) -> bool:
    """Check that an incremental snapshot contains stable identities and validated update timestamps."""
    try:
        return all(
            type(r["id"]) is int and type(r["number"]) is int and timestamp(r["updated_at"], required=True)
            for r in records
        )
    except (KeyError, TypeError, ValueError):
        return False


def changed_pulls(identity: str, lower: datetime) -> list[dict]:
    """Read updated-descending PR pages until the overlap boundary is crossed."""
    endpoint = f"repos/{identity}/pulls?state=all&per_page=100&sort=updated&direction=desc"
    if HTTP is None:
        raise RuntimeError("Incremental PR pagination needs the persistent HTTP transport")
    previous = None

    def stop(page: list[dict]) -> bool:
        """Validate ordering, including page boundaries, before stopping early."""
        nonlocal previous
        for row in page:
            updated = datetime.fromisoformat(timestamp(row["updated_at"], required=True))
            if previous is not None and updated > previous:
                raise ValueError("Unordered PR update stream")
            previous = updated
        return bool(page and previous < lower)

    return HTTP.pages(endpoint, stop=stop)


def graphql_population(identity: str, kind: str) -> list[dict]:
    """Traverse the entire GraphQL connection, rejecting ambiguous or incomplete REST equivalents."""
    if not valid_repository(identity) or kind not in KINDS:
        raise ValueError("Invalid GraphQL population")
    owner, name = identity.split("/")
    connection = "issues" if kind == "issues" else "pullRequests"
    extra = (
        "labels(first: 100) { totalCount pageInfo { hasNextPage } nodes { name } }" if kind == "issues" else "mergedAt"
    )
    fields = "fullDatabaseId number state createdAt closedAt updatedAt author { login __typename } " + extra
    page_size = 50 if kind == "issues" else 100
    states = "OPEN, CLOSED" if kind == "issues" else "OPEN, CLOSED, MERGED"
    cursor, seen, cursors, records, expected = None, set(), set(), [], None
    while True:
        after = ", after: " + json.dumps(cursor) if cursor else ""
        query = (
            f"query Population {{ repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) "
            f"{{ {connection}(first: {page_size}{after}, states: [{states}], "
            "orderBy: {field: CREATED_AT, direction: ASC}) "
            f"{{ totalCount pageInfo {{ hasNextPage endCursor }} nodes {{ {fields} }} }} }} }}"
        )
        page = graphql(query)["repository"][connection]
        total = page["totalCount"]
        if type(total) is not int or total < 0 or (expected is not None and total != expected):
            raise ValueError("Changing GraphQL population")
        expected = total
        for node in page["nodes"]:
            actor = node["author"]
            if (
                not actor
                or actor["__typename"] not in {"User", "Bot"}
                or not isinstance(actor.get("login"), str)
                or not actor["login"]
            ):
                raise ValueError("Ambiguous GraphQL actor; use REST")
            identifier = node["fullDatabaseId"]
            if isinstance(identifier, str) and re.fullmatch(r"[0-9]+", identifier):
                identifier = int(identifier)
            if type(identifier) is not int or identifier <= 0 or identifier in seen:
                raise ValueError("Incomplete GraphQL identities")
            seen.add(identifier)
            state = node["state"]
            if state not in {"OPEN", "CLOSED", "MERGED"} or (kind == "issues" and state == "MERGED"):
                raise ValueError("Invalid GraphQL state")
            row = {
                "id": identifier,
                "number": node["number"],
                "state": "open" if state == "OPEN" else "closed",
                "created_at": node["createdAt"],
                "updated_at": node["updatedAt"],
                "closed_at": node["closedAt"],
                "user": {"login": actor["login"], "type": actor["__typename"]},
            }
            if kind == "issues":
                labels = node["labels"]
                if (
                    labels["pageInfo"]["hasNextPage"]
                    or len(labels["nodes"]) != labels["totalCount"]
                    or not all(isinstance(label.get("name"), str) for label in labels["nodes"])
                ):
                    raise ValueError("Incomplete GraphQL labels")
                row["labels"] = labels["nodes"]
            else:
                row["merged_at"] = node["mergedAt"]
                if (state == "MERGED") != bool(row["merged_at"]):
                    raise ValueError("Invalid GraphQL merge state")
            records.append(row)
        info = page["pageInfo"]
        if not info["hasNextPage"]:
            break
        next_cursor = info["endCursor"]
        if (
            not isinstance(next_cursor, str)
            or not next_cursor
            or next_cursor in cursors
            or not page["nodes"]
            or len(records) >= total
        ):
            raise ValueError("Invalid GraphQL cursor")
        cursors.add(next_cursor)
        cursor = next_cursor
    if len(records) != expected or len({row["number"] for row in records}) != expected:
        raise ValueError("Incomplete GraphQL population")
    return records


def merge_changed_records(previous: list[dict], changed: list[dict]) -> list[dict]:
    """Apply repository-number/immutable-ID replacement in linear time before sorting."""
    by_number = {row["number"]: row for row in previous}
    by_id: dict[int, set[int]] = {}
    for number, row in by_number.items():
        by_id.setdefault(row["id"], set()).add(number)
    for row in changed:
        number, identity = row["number"], row["id"]
        # Remove old numbers for this ID (e.g. a transferred issue).
        for old_number in by_id.pop(identity, set()):
            by_number.pop(old_number, None)
        # A different ID may already occupy the incoming number.
        replaced = by_number.get(number)
        if replaced is not None:
            by_id[replaced["id"]].discard(number)
        by_number[number] = row
        by_id.setdefault(identity, set()).add(number)
    return [by_number[number] for number in sorted(by_number)]


def synchronize_kind(
    identity: str, kind: str, patterns: list[str], cache: SyncCache, *, optimized: bool = False, cache_minutes: int = 0
) -> dict:
    """Reconcile complete populations periodically and merge bounded update windows between them."""
    recent = cache.recent(cache_minutes)
    if recent is not None and valid_sync_rows(recent["records"]):
        return {
            "state": "available",
            "reason": "Reused bounded-age API snapshot; no live refresh.",
            "records": recent["records"],
            "full_reconciled_at": recent["full_at"],
            "fetched_at": recent["last_at"],
        }
    previous = cache.previous()
    if previous is not None and valid_sync_rows(previous["records"]):
        try:
            lower = datetime.fromisoformat(previous["last_at"]) - timedelta(hours=1)
            if kind == "issues":
                query = urlencode({"state": "all", "per_page": 100, "since": lower.isoformat()})
                rows = api_pages(f"repos/{identity}/issues?{query}")
            else:
                rows = changed_pulls(identity, lower)
            changed = normalize_records(rows, kind, patterns)
            if not valid_sync_rows(changed):
                raise ValueError("Incomplete incremental identity fields")
            records = merge_changed_records(previous["records"], changed)
            cache.save(records, previous)
            return {
                "state": "available",
                "reason": "Incremental API snapshot; deletions/older changes reconciled periodically.",
                "records": records,
                "full_reconciled_at": previous["full_at"],
                "fetched_at": cache.now.isoformat(),
            }
        except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError):
            pass  # Retry authoritatively rather than returning an incomplete update.
    records = None
    source = "REST"
    if optimized:
        try:
            records = normalize_records(graphql_population(identity, kind), kind, patterns)
            if not valid_sync_rows(records):
                records = None
            else:
                source = "GraphQL"
        except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError):
            pass
    if records is None:
        rows = api_pages(f"repos/{identity}/{kind}?state=all&per_page=100")
        records = normalize_records(rows, kind, patterns)
    if valid_sync_rows(records):
        cache.save(records, None)
    reason = "Complete GraphQL API snapshot." if source == "GraphQL" else "Complete API snapshot."
    return {
        "state": "available",
        "reason": reason,
        "records": records,
        "full_reconciled_at": cache.now.isoformat(),
        "fetched_at": cache.now.isoformat(),
    }


def collect_github(
    item: dict[str, Any],
    repository: Path,
    config: dict[str, Any],
    status: dict[str, str],
    *,
    database: Path | None = None,
    cache_key: str = "",
    auth_scope: str | None = None,
    fresh: bool = False,
    optimized: bool = False,
) -> dict[str, Any]:
    """Collect issues and PRs independently, keeping unavailable distinct from empty."""
    identity = resolve_github(item, repository) if status["state"] == "available" else None
    snapshot: dict[str, Any] = {"repository": identity, "fetched_at": datetime.now(UTC).isoformat()}
    for kind in KINDS:
        if status["state"] != "available":
            snapshot[kind] = {**status, "records": []}
        elif not identity:
            snapshot[kind] = {
                "state": "unavailable",
                "reason": "No valid GitHub.com repository metadata or origin.",
                "records": [],
            }
        else:
            try:
                patterns = config.get("bot_patterns", [])
                cache = SyncCache(
                    database,
                    f"{kind}:{cache_key or identity}",
                    identity,
                    auth_scope,
                    config.get("github_full_reconcile_hours", 168),
                    enabled=config.get("github_incremental_enabled", False),
                    fresh=fresh,
                    policy=["bug-label-v1", patterns],
                )
                snapshot[kind] = synchronize_kind(
                    identity,
                    kind,
                    patterns,
                    cache,
                    optimized=optimized,
                    cache_minutes=config.get("github_snapshot_cache_minutes", 0),
                )
            except RuntimeError as error:
                snapshot[kind] = {"state": "unavailable", "reason": str(error), "records": []}
            except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError):
                snapshot[kind] = {
                    "state": "unavailable",
                    "reason": "GitHub API response or execution failed.",
                    "records": [],
                }
    return snapshot


def snapshot_data(
    metadata: list[dict[str, Any]], repositories: list[str], kind: str, enabled: bool = True
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Scope cached records and coverage to requested names, including missing snapshots."""
    by_name = {item["name"]: item.get("github", {}) for item in metadata}
    records, coverage = [], []
    for name in repositories:
        snapshot = by_name.get(name, {}) if enabled else {}
        fallback = {
            "state": "unavailable" if enabled else "disabled",
            "reason": "Run analysis to collect GitHub data." if enabled else "Disabled in settings.yaml.",
        }
        result = snapshot.get(kind, fallback)
        coverage.append(
            {
                "repo": name,
                "github": snapshot.get("repository"),
                "state": result["state"],
                "reason": result["reason"],
                "fetched_at": result.get("fetched_at", snapshot.get("fetched_at")),
                "full_reconciled_at": result.get("full_reconciled_at"),
            }
        )
        if result["state"] == "available":
            records.extend({"repo": name, **row} for row in result["records"])
    return pd.DataFrame(records, columns=COLUMNS), coverage


def github_events(records: pd.DataFrame, kind: str, tz: str) -> pd.DataFrame:
    """Represent creation, latest closure, and merge as distinct dated events."""
    events = []
    for field, label in [("created_at", "Opened"), ("closed_at", "Closed"), ("merged_at", "Merged")]:
        if field == "merged_at" and kind == "issues":
            continue
        subset = records[records[field].notna()].copy()
        if field == "closed_at" and kind == "pulls":
            subset = subset[subset.state != "merged"]
        subset["date"] = pd.to_datetime(subset[field], utc=True, format="mixed").dt.tz_convert(tz).dt.date
        subset["event"] = label
        events.append(subset[["repo", "number", "author", "is_bot", "date", "event"]])
    return pd.concat(events, ignore_index=True)


def filter_events(
    records: pd.DataFrame,
    kind: str,
    tz: str,
    start: Any,
    end: Any,
    *,
    authors: list[str] | None = None,
    humans_only: bool = False,
) -> pd.DataFrame:
    """Filter GitHub lifecycle events by event date and GitHub author, not Git identity."""
    events = github_events(records, kind, tz)
    if humans_only:
        events = events[~events.is_bot.astype(bool)]
    if authors is not None:
        events = events[events.author.isin(authors)]
    # Event dates are already localized calendar days, not UTC instants.
    return events[calendar_mask(events.date, "UTC", start, end)]


def snapshot_summary(records: pd.DataFrame, coverage: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    """Return all-history snapshot counts, with explicit coverage and null for unavailable totals."""
    available = sum(item["state"] == "available" for item in coverage)
    counts = {
        "total": len(records),
        "open": int((records.state == "open").sum()),
        "closed": int((records.state == "closed").sum()),
    }
    if kind == "pulls":
        counts["merged"] = int((records.state == "merged").sum())
    state = "unavailable"
    if coverage and available == len(coverage):
        state = "available"
    elif available:
        state = "partial"
    elif coverage and all(item["state"] == "disabled" for item in coverage):
        state = "disabled"
    return {
        "repositories_available": available,
        "repositories_requested": len(coverage),
        "state": state,
        **{key: value if available else None for key, value in counts.items()},
    }
