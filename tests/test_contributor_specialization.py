"""Test contributor specialization behavior."""

from types import SimpleNamespace

import pandas as pd
import pytest

from contribution_analytics.contributor_specialization import contributor_specialization


def test_distinct_directory_commit_touches():
    """Verify distinct directory commit touches."""
    data = pd.DataFrame(
        {"repo": ["r"] * 4, "contributor": ["a"] * 4, "sha": ["1", "1", "2", "2"], "directory": ["x", "x", "x", "y"]}
    )
    row = contributor_specialization(SimpleNamespace(files=data)).iloc[0]
    assert row.total_touches == 3 and row.dominant_directory == "x"
    assert row.hhi == pytest.approx(5 / 9)
