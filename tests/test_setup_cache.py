"""Verify that setup stamps are positive-only, exact and bounded in age."""

from scripts import setup_cache


def test_setup_stamp_changes_and_expires(tmp_path, monkeypatch):
    """Expired or changed fingerprints do not skip real verification."""
    stamp = tmp_path / "stamp.json"
    monkeypatch.setattr(setup_cache, "time", lambda: 100.0)
    setup_cache.mark(stamp, "a")
    assert setup_cache.verified(stamp, "a")
    assert not setup_cache.verified(stamp, "b")
    monkeypatch.setattr(setup_cache, "time", lambda: 100.0 + setup_cache.MAX_AGE)
    assert not setup_cache.verified(stamp, "a")
