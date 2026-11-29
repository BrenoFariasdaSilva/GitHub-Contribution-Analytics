"""Test dependency inventory behavior."""

from types import SimpleNamespace

import pandas as pd

from contribution_analytics.dependency_inventory import dependency_inventory


def test_inventory_does_not_infer_dependency_versions():
    """Verify inventory does not infer dependency versions."""
    loc = pd.DataFrame({"repo": ["r"] * 4, "path": ["x/requirements-dev.txt", "package.json", "yarn.lock", "a.py"]})
    result = dependency_inventory(SimpleNamespace(loc=loc))
    assert result.kind.tolist() == ["manifest", "manifest", "lockfile"]
    assert result.ecosystem.tolist() == ["Python", "JavaScript", "JavaScript"]
