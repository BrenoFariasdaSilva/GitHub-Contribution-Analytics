"""Test test source composition behavior."""

from types import SimpleNamespace

import pandas as pd

from contribution_analytics.test_source_composition import test_source_composition as composition


def test_ratio_is_not_coverage():
    """Verify ratio is not coverage."""
    loc = pd.DataFrame(
        {
            "repo": ["r", "r", "s"],
            "path": ["a.py", "test_a.py", "test_b.py"],
            "file_category": ["source", "test", "test"],
            "physical_loc": [10, 20, 4],
        }
    )
    result = composition(SimpleNamespace(loc=loc))
    assert result.test_to_source_loc_pct.iloc[0] == 200
    assert pd.isna(result.test_to_source_loc_pct.iloc[1])
