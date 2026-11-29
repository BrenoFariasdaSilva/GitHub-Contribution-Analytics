"""Bounded-freshness synchronization state for mutable GitHub observations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from contribution_analytics.disk_cache import fingerprint
from contribution_analytics.sqlite_cache import SQLiteCache


class SyncCache:
    """Reuse only a complete snapshot with matching identity, policy and reconciliation age."""

    def __init__(
        self,
        database: Path | None,
        namespace: str,
        identity: str,
        auth_scope: str | None,
        hours: int,
        *,
        enabled: bool,
        fresh: bool,
        policy=None,
    ):
        """Disable reads when an authenticated scope or storage is absent."""
        signature = fingerprint(["mutable-sync-v1", identity.casefold(), auth_scope, policy])
        self.store = (
            SQLiteCache(database, namespace, signature) if enabled and database is not None and auth_scope else None
        )
        self.hours = hours
        self.now = datetime.now(timezone.utc)
        self.saved = self.store.read() if self.store and not fresh else None

    def previous(self) -> dict | None:
        """Reject corrupt, expired or future-dated state, requiring a full reconciliation."""
        try:
            state = self.saved["snapshot"]
            full = datetime.fromisoformat(state["full_at"])
            last = datetime.fromisoformat(state["last_at"])
            if (
                not timedelta(0) <= self.now - full < timedelta(hours=self.hours)
                or not full <= last <= self.now
                or not isinstance(state["records"], list)
                or not all(isinstance(row, dict) for row in state["records"])
            ):
                return None
            return state
        except (KeyError, TypeError, ValueError):
            return None

    def recent(self, minutes: int) -> dict | None:
        """Return a bounded-age complete snapshot without advancing either reconciliation timestamp."""
        previous = self.previous() if minutes > 0 else None
        if previous and self.now - datetime.fromisoformat(previous["last_at"]) < timedelta(minutes=minutes):
            return previous
        return None

    def save(self, records: list[dict], previous: dict | None) -> bool:
        """Publish a complete successful synchronization with its original start timestamp."""
        if self.store is None:
            return True
        state = {
            "full_at": previous["full_at"] if previous else self.now.isoformat(),
            "last_at": self.now.isoformat(),
            "records": records,
        }
        return self.store.replace({"snapshot": state})
