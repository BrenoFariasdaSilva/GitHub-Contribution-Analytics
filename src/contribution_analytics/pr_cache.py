"""Bounded-freshness cache for mutable merged PR details and review observations."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from contribution_analytics.disk_cache import fingerprint, read_cache, write_cache
from contribution_analytics.sqlite_cache import SQLiteCache


def revision(pr: dict) -> list | None:
    """Only reuse a record identified by GitHub's fresh PR ID and update timestamp."""
    if type(pr.get("id")) is not int or not pr.get("updated_at"):
        return None
    return [pr["id"], pr["number"], pr["created_at"], pr["merged_at"], pr["updated_at"]]


class PullCache:
    """Cache complete observations within a configured age and authenticated identity."""

    def __init__(
        self,
        path: Path | None,
        identity: str,
        auth_scope: str | None,
        hours: int,
        *,
        fresh=False,
        database: Path | None = None,
    ):
        """Disable reuse if authentication cannot be bound to the local cache."""
        self.path = path if auth_scope and hours > 0 else None
        self.signature = fingerprint(["pull-details-v1", identity.casefold(), auth_scope])
        self.hours = hours
        self.store = (
            SQLiteCache(database, "pull:" + path.stem, self.signature)
            if database is not None and self.path is not None
            else None
        )
        existing = self.store.read() if self.store and not fresh else None
        self.saved = (existing if existing is not None else read_cache(self.path, self.signature)) if not fresh else {}
        self.records: dict = {}
        self.dirty: dict = {}
        self.checkpointed = False
        self.misses: Counter[str] = Counter()
        self.disabled_reason = (
            "fresh refresh"
            if fresh
            else "cache disabled"
            if not hours
            else "authentication scope unavailable"
            if not auth_scope
            else None
        )

    def get(self, pr: dict, now: datetime) -> dict | None:
        """Return an unchanged, unexpired complete PR measurement or a cache miss."""
        key = revision(pr)
        item = self.saved.get(str(pr["number"]))
        if self.disabled_reason:
            self.misses[self.disabled_reason] += 1
            return None
        if key is None:
            self.misses["missing PR revision"] += 1
            return None
        if not isinstance(item, dict):
            self.misses["no compatible entry"] += 1
            return None
        if item.get("revision") != key:
            self.misses["revision changed"] += 1
            return None
        try:
            row = item["row"]
            if not complete(row):
                self.misses["incomplete observation"] += 1
                return None
            observed = datetime.fromisoformat(row["detail_collected_at"])
            if not timedelta(0) <= now - observed < timedelta(hours=self.hours):
                self.misses["expired observation"] += 1
                return None
        except (KeyError, TypeError, ValueError):
            self.misses["invalid observation"] += 1
            return None
        self.records[str(pr["number"])] = item
        return row.copy()

    def put(self, pr: dict, row: dict) -> None:
        """Keep only full successful results; retry partial or failed PRs next time."""
        key = revision(pr)
        if self.path is not None and key is not None and complete(row):
            self.records[str(pr["number"])] = {"revision": key, "row": row}
            self.dirty[str(pr["number"])] = self.records[str(pr["number"])]

    def checkpoint(self) -> bool:
        """Retain unvisited entries during an interrupted refresh, without publishing metrics."""
        combined = {**self.saved, **self.records}
        if self.store:
            success = self.store.merge(self.dirty) if self.checkpointed else self.store.replace(combined)
            if success:
                self.checkpointed = True
                self.dirty.clear()
                return True
            self.checkpointed = False
        return write_cache(self.path, self.signature, combined)

    def save(self) -> bool:
        """Prune removed or inaccessible PRs and persist successful current observations."""
        return self.persist(self.records)

    def persist(self, records: dict) -> bool:
        """Migrate compatible legacy observations and retain JSON fallback if SQLite fails."""
        if self.store and self.store.replace(records):
            return True
        return write_cache(self.path, self.signature, records)


def complete(row: dict) -> bool:
    """Details and the entire submitted-review collection must both have succeeded."""
    return (
        isinstance(row, dict)
        and type(row.get("additions")) is int
        and type(row.get("deletions")) is int
        and row.get("review_state") == "available"
        and isinstance(row.get("reviewer_logins"), list)
        and isinstance(row.get("detail_collected_at"), str)
    )
