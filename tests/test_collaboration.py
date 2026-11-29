"""Collaboration graph edge count tests."""

from types import SimpleNamespace

import pandas as pd

from contribution_analytics.collaboration import shared_files


def test_shared_files():
    """Repeated changes by the same contributor do not inflate shared paths."""
    files = pd.DataFrame({"repo": ["r"] * 4, "path": ["x", "x", "x", "y"], "contributor": ["a", "a", "b", "b"]})
    rows = shared_files(SimpleNamespace(files=files))
    assert rows.shared_files.tolist() == [1]
