"""Local, versioned JSON cache helpers; never deserialize executable data."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any


def fingerprint(value: Any) -> str:
    """Hash structured policy information without storing sensitive configuration values."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def read_cache(path: Path | None, signature: str) -> dict:
    """Reject absent, invalid or incompatible caches and rebuild from authoritative data."""
    if path is not None:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and payload.get("signature") == signature:
                records = payload.get("records")
                if isinstance(records, dict):
                    return records
        except (OSError, ValueError, UnicodeError):
            pass
    return {}


def write_json(path: Path, payload: dict) -> bool:
    """Atomically persist JSON, without discarding computed results on an I/O failure."""
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", delete=False) as handle:
            temp = Path(handle.name)
            json.dump(payload, handle, separators=(",", ":"))
        os.replace(temp, path)
        return True
    except OSError:
        return False
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def write_cache(path: Path | None, signature: str, records: dict) -> bool:
    """Replace one versioned cache atomically; missing cache path means no persistence."""
    return path is None or write_json(path, {"signature": signature, "records": records})
