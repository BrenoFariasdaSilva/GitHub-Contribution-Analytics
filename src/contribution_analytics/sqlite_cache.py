"""Transactional private API cache; JSON values only, never executable serialization."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock

# Concurrent WAL initialization can return SQLITE_BUSY without waiting for the busy timeout.
_SETUP_LOCK = Lock()


class SQLiteCache:
    """Store independent versioned namespaces in a shared local database."""

    def __init__(self, path: Path, namespace: str, signature: str):
        """Bind all reads and writes to an explicit cache identity."""
        self.path = path
        self.namespace = namespace
        self.signature = signature

    def connect(self) -> sqlite3.Connection:
        """Open a short-lived connection with bounded contention handling."""
        with _SETUP_LOCK:
            return self._open_database()

    def _open_database(self) -> sqlite3.Connection:
        """Initialize the journal and schema before allowing another collector to connect."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
        db = sqlite3.connect(self.path, timeout=15)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                "CREATE TABLE IF NOT EXISTS cache_namespaces (namespace TEXT PRIMARY KEY, signature TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS cache_records (namespace TEXT NOT NULL, signature TEXT NOT NULL, "
                "key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY(namespace, signature, key))"
            )
        except BaseException:
            db.close()
            raise
        return db

    def read(self) -> dict | None:
        """Return matching records, or None for absent or unusable storage."""
        try:
            with closing(self.connect()) as db:
                marker = db.execute(
                    "SELECT signature FROM cache_namespaces WHERE namespace=?", (self.namespace,)
                ).fetchone()
                rows = db.execute(
                    "SELECT key, value FROM cache_records WHERE namespace=? AND signature=?",
                    (self.namespace, self.signature),
                ).fetchall()
            return {key: json.loads(value) for key, value in rows} if marker == (self.signature,) else None
        except (OSError, sqlite3.Error, ValueError):
            return None

    def merge(self, records: dict) -> bool:
        """Upsert a batch under the same identity; never merge incompatible namespaces."""
        try:
            with closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                marker = db.execute(
                    "SELECT signature FROM cache_namespaces WHERE namespace=?", (self.namespace,)
                ).fetchone()
                if marker != (self.signature,):
                    return False
                db.executemany(
                    "INSERT OR REPLACE INTO cache_records VALUES (?, ?, ?, ?)",
                    (
                        (self.namespace, self.signature, str(k), json.dumps(v, separators=(",", ":")))
                        for k, v in records.items()
                    ),
                )
            return True
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return False

    def replace(self, records: dict) -> bool:
        """Replace one namespace atomically, including pruning removed entries."""
        try:
            with closing(self.connect()) as db, db:
                db.execute("INSERT OR REPLACE INTO cache_namespaces VALUES (?, ?)", (self.namespace, self.signature))
                db.execute("DELETE FROM cache_records WHERE namespace=?", (self.namespace,))
                db.executemany(
                    "INSERT INTO cache_records VALUES (?, ?, ?, ?)",
                    (
                        (self.namespace, self.signature, str(k), json.dumps(v, separators=(",", ":")))
                        for k, v in records.items()
                    ),
                )
            return True
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return False
