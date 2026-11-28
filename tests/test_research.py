"""Test shared research definitions and availability contract."""
from datetime import date

import pandas as pd

from contribution_analytics.research import MetricContext, MetricSpec, definitions, table_state


def test_missing_collection_not_zero():
    """An enabled but missing snapshot cannot produce a numeric result."""
    frame = pd.DataFrame()
    ctx = MetricContext(frame, frame, frame, [], ["r"], {"timezone": "UTC"}, date.today(), date.today())
    spec = MetricSpec("sample", "Sample", "Overview", "Test", "Snapshot", lambda _: pd.DataFrame({"n": [0]}),
                      coverage_key="test")
    result, coverage, state = table_state(ctx, spec)
    assert result.empty and state == "unavailable" and coverage.state.tolist() == ["not collected"]
    assert not definitions().empty
