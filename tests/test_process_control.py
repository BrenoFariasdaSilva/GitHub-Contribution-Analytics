"""Test process control behavior."""

from datetime import date
from types import SimpleNamespace

import pandas as pd

from contribution_analytics.process_control import process_control


def test_process_control_no_lookahead():
    """Verify process control no lookahead."""
    frame = pd.DataFrame(
        {
            "repo": ["r"] * 9,
            "author_date": pd.date_range("2024-01-01", periods=9, freq="W-MON"),
            "is_merge": False,
            "additions": [1] * 8 + [100],
            "deletions": 0,
        }
    )
    ctx = SimpleNamespace(
        commits=frame, repositories=["r"], start=date(2024, 1, 1), end=date(2024, 3, 3), timezone="UTC"
    )
    result = process_control(ctx)
    assert result.center.iloc[:8].isna().all()
    assert result.center.iloc[8] == 1 and result.signal.iloc[8]
