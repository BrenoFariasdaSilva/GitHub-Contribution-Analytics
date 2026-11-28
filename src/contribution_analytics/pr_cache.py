"""Bounded-freshness cache for mutable merged PR details and review observations."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from contribution_analytics.disk_cache import fingerprint, read_cache, write_cache


def revision(pr: dict) -> list | None:
    """Only reuse a record identified by GitHub's fresh PR ID and update timestamp."""
    if type(pr.get("id")) is not int or not pr.get("updated_at"):
        return None
    return [pr["id"], pr["number"], pr["created_at"], pr["merged_at"], pr["updated_at"]]


class PullCache:
    """Cache complete observations within a configured age and authenticated identity."""

    def __init__(self, path: Path | None, identity: str, auth_scope: str | None, hours: int, *, fresh=False):
        """Disable reuse if authentication cannot be bound to the local cache."""
        self.path = path if auth_scope and hours > 0 else None
        self.signature = fingerprint(["pull-details-v1", identity.casefold(), auth_scope])
        self.hours = hours
        self.saved = read_cache(self.path, self.signature) if not fresh else {}
        self.records: dict = {}

    def get(self, pr: dict, now: datetime) -> dict | None:
        """Return an unchanged, unexpired complete PR measurement or a cache miss."""
        key = revision(pr)
        item = self.saved.get(str(pr["number"]))
        if key is None or not isinstance(item, dict) or item.get("revision") != key:
            return None
        try:
            row = item["row"]
            if not complete(row):
                return None
            observed = datetime.fromisoformat(row["detail_collected_at"])
            if not timedelta(0) <= now - observed < timedelta(hours=self.hours):
                return None
        except (KeyError, TypeError, ValueError):
            return None
        self.records[str(pr["number"])] = item
        return row.copy()

    def put(self, pr: dict, row: dict) -> None:
        """Keep only full successful results; retry partial or failed PRs next time."""
        key = revision(pr)
        if self.path is not None and key is not None and complete(row):
            self.records[str(pr["number"])] = {"revision": key, "row": row}

    def save(self) -> bool:
        """Prune removed or inaccessible PRs and persist successful current observations."""
        return write_cache(self.path, self.signature, self.records)


def complete(row: dict) -> bool:
    """Details and the entire submitted-review collection must both have succeeded."""
    return (isinstance(row, dict) and type(row.get("additions")) is int and type(row.get("deletions")) is int
            and row.get("review_state") == "available" and isinstance(row.get("reviewer_logins"), list)
            and isinstance(row.get("detail_collected_at"), str))
