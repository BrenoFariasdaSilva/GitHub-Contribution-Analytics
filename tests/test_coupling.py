"""Co-change relationship tests."""

from types import SimpleNamespace

import pandas as pd

from contribution_analytics.coupling import temporal_coupling


def test_coupling():
    """A pair changed in two of three commits has Jaccard 2/3."""
    commits = pd.DataFrame({"repo": ["r"] * 3, "sha": ["1", "2", "3"], "is_merge": False})
    files = pd.DataFrame({"repo": ["r"] * 5, "sha": ["1", "1", "2", "2", "3"], "path": ["a", "b", "a", "b", "a"]})
    result = temporal_coupling(SimpleNamespace(commits=commits, files=files)).iloc[0]
    assert result.cochanges == 2 and result.jaccard == 2 / 3
