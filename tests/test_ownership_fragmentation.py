"""Test ownership fragmentation behavior."""

from types import SimpleNamespace

import pytest

from contribution_analytics.ownership_fragmentation import ownership_fragmentation


def test_weighted_diversity():
    """Verify weighted diversity."""
    records = [
        {"path": "x", "contributor": "a", "lines": 2},
        {"path": "x", "contributor": "b", "lines": 2},
        {"path": "y", "contributor": "a", "lines": 6},
    ]
    ctx = SimpleNamespace(
        repositories=["r"], metadata=[{"name": "r", "ownership": {"state": "available", "records": records}}]
    )
    row = ownership_fragmentation(ctx).iloc[0]
    assert row.multi_owner_files_pct == 50
    assert row.weighted_fragmentation == pytest.approx(0.2)
