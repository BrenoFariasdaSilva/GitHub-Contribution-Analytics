"""Private, persistent stage timing and request counters for local performance diagnosis."""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


class PerformanceRun:
    """Associate CLI, bootstrap, background worker and dashboard events with one invocation."""

    def __init__(self, root: Path, run_id: str | None = None):
        """Keep telemetry local; callers opt in before constructing a recorder."""
        self.path = root / "data" / "cache" / "performance.sqlite3"
        self.run_id = run_id or os.environ.get("CONTRIBUTION_ANALYTICS_RUN_ID") or uuid.uuid4().hex

    def record(
        self,
        component: str,
        stage: str,
        value: float,
        *,
        scope: str = "",
        status: str = "complete",
        unit: str = "seconds",
        once: bool = False,
    ) -> None:
        """Append one timing or counter without allowing diagnostic failures to break analytics."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
            with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS performance_events (id INTEGER PRIMARY KEY, "
                    "run_id TEXT NOT NULL, at TEXT NOT NULL, component TEXT NOT NULL, scope TEXT NOT NULL, "
                    "stage TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL, status TEXT NOT NULL)"
                )
                # BEGIN IMMEDIATE serializes the optional check-and-insert across dashboard sessions.
                db.execute("BEGIN IMMEDIATE")
                if (
                    once
                    and db.execute(
                        "SELECT 1 FROM performance_events WHERE run_id=? AND component=? AND "
                        "scope=? AND stage=? LIMIT 1",
                        (self.run_id, component, scope, stage),
                    ).fetchone()
                ):
                    return
                db.execute(
                    "INSERT INTO performance_events(run_id, at, component, scope, stage, value, unit, status) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        self.run_id,
                        datetime.now(timezone.utc).isoformat(),
                        component,
                        scope,
                        stage,
                        float(value),
                        unit,
                        status,
                    ),
                )
        except (OSError, sqlite3.Error, ValueError, TypeError):
            pass


def recent_performance(root: Path, limit: int = 100) -> list[dict]:
    """Read recent diagnostic rows without creating a database or exposing credentials."""
    path = root / "data" / "cache" / "performance.sqlite3"
    if not path.is_file():
        return []
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            return [
                dict(row)
                for row in db.execute(
                    "SELECT run_id, at, component, scope, stage, value, unit, status FROM performance_events "
                    "ORDER BY id DESC LIMIT ?",
                    (max(1, min(limit, 10000)),),
                )
            ]
    except (OSError, sqlite3.Error):
        return []


def repository_weights(root: Path) -> dict[str, float]:
    """Use the latest successful per-repository timing only as a scheduling hint."""
    path = root / "data" / "cache" / "performance.sqlite3"
    if not path.is_file():
        return {}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
            rows = db.execute(
                "SELECT scope, value FROM performance_events WHERE id IN ("
                "SELECT MAX(id) FROM performance_events WHERE component='cli' AND stage='repository total' "
                "AND status='complete' AND unit='seconds' AND scope LIKE 'repo:%' GROUP BY scope)"
            )
            result = {}
            for scope, value in rows:
                if value >= 0:
                    result.setdefault(scope[5:], float(value))
            return result
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return {}
