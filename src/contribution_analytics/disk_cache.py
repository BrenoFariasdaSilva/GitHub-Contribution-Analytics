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


def write_cache(path: Path | None, signature: str, records: dict) -> bool:
    """Replace one cache atomically; a cache write failure must not discard valid results."""
    if path is None:
        return True
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", delete=False) as handle:
            temp = Path(handle.name)
            json.dump({"signature": signature, "records": records}, handle, separators=(",", ":"))
        os.replace(temp, path)
        return True
    except OSError:
        return False
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
