"""Test reviewer concentration behavior."""

from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pytest

from contribution_analytics.reviewer_concentration import reviewer_concentration


def test_concentration():
    """Verify concentration."""
    edges = pd.DataFrame({"repo": ["r"] * 3, "reviewer": ["a", "a", "b"], "reviewed_prs": [2, 1, 1]})
    with patch("contribution_analytics.reviewer_concentration.review_network", return_value=edges):
        result = reviewer_concentration(SimpleNamespace())
    assert result.share_pct.tolist() == [75, 25]
    assert result.hhi.iloc[0] == pytest.approx(0.625)
