"""Robust anomaly detection uses only previous weeks."""

from datetime import date
from types import SimpleNamespace

import pandas as pd

from contribution_analytics.anomalies import churn_anomalies


def test_anomaly_no_lookahead():
    """A spike after eight variable weeks is detected; warmup is not classified."""
    dates = pd.date_range("2025-01-06", periods=9, freq="W-MON", tz="UTC")
    commits = pd.DataFrame(
        {
            "repo": "r",
            "sha": list(map(str, range(9))),
            "is_merge": False,
            "author_date": dates,
            "additions": [10, 11, 9, 10, 12, 8, 10, 11, 500],
            "deletions": 0,
        }
    )
    ctx = SimpleNamespace(commits=commits, timezone="UTC", start=date(2025, 1, 6), end=date(2025, 3, 9))
    rows = churn_anomalies(ctx)
    assert rows.iloc[0].anomaly is None
    assert bool(rows.iloc[-1].anomaly)
