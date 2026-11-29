"""Verify atomic publication and failure preservation for cached dashboard startup."""

import json

import pytest

from contribution_analytics.snapshots import FILES, new_snapshot, snapshot_path
from contribution_analytics.startup_policy import compatible_snapshot, source_signature


def test_snapshot_publication_and_failure(tmp_path):
    """Readers keep their generation while a replacement is prepared or fails."""
    root = tmp_path / "data" / "processed"
    config = {"repositories": {"r": {"path": "/local"}}}
    with new_snapshot(root) as folder:
        for name in FILES:
            (folder / name).write_text("old", encoding="utf-8")
        (folder / "metadata.json").write_text(
            json.dumps([{"name": "r", "source_signature": source_signature(config["repositories"]["r"], config)}]),
            encoding="utf-8",
        )
    old = snapshot_path(root)
    assert compatible_snapshot(tmp_path, config)
    authenticated = {**config, "github_enabled": True}
    assert not compatible_snapshot(tmp_path, authenticated)
    with new_snapshot(root) as folder:
        for name in FILES:
            (folder / name).write_text("old", encoding="utf-8")
        metadata = [
            {
                "name": "r",
                "github_auth_scope": "current",
                "source_signature": source_signature(authenticated["repositories"]["r"], authenticated),
            }
        ]
        (folder / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    assert compatible_snapshot(tmp_path, authenticated, "current")
    assert not compatible_snapshot(tmp_path, authenticated, "other")
    old = snapshot_path(root)
    with pytest.raises(RuntimeError), new_snapshot(root) as folder:
        (folder / "commits.csv").write_text("incomplete", encoding="utf-8")
        assert snapshot_path(root) == old
        raise RuntimeError("interrupted")
    assert snapshot_path(root) == old
    with new_snapshot(root) as folder:
        for name in FILES:
            (folder / name).write_text("new", encoding="utf-8")
    assert snapshot_path(root) != old
    assert (old / "commits.csv").read_text() == "old"


def test_incomplete_generation_is_never_published(tmp_path):
    """Normal exit cannot publish incomplete files, and temporary generations are cleaned."""
    root = tmp_path / "processed"
    with pytest.raises(ValueError, match="Incomplete processed snapshot"), new_snapshot(root) as folder:
        (folder / "commits.csv").write_text("partial", encoding="utf-8")
    assert not folder.exists()
    assert not (root / "CURRENT").exists()
    with pytest.raises(FileNotFoundError):
        snapshot_path(root)


def test_snapshot_marker_cannot_escape_processed_root(tmp_path):
    """Reject malformed and traversal markers before following them."""
    (tmp_path / "CURRENT").write_text("../outside\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid processed snapshot marker"):
        snapshot_path(tmp_path)


def test_exclusive_lock_rejects_second_writer(tmp_path):
    """A lock prevents simultaneous writers and is reusable after release."""
    from contribution_analytics.snapshots import exclusive_lock

    lock = tmp_path / "writer.lock"
    with exclusive_lock(lock):
        with pytest.raises(RuntimeError, match="writer is already active"), exclusive_lock(lock):
            pytest.fail("Second writer acquired the lock")
    with exclusive_lock(lock):
        assert lock.is_file()
