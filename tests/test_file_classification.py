"""Classification and scope regression tests."""

from contribution_analytics.file_classification import classify_path
from contribution_analytics.git import excluded


def test_categories():
    """Generated rules beat source, while tests are distinct from production source."""
    assert classify_path("src/foo.generated.ts") == "generated"
    assert classify_path("tests/foo.py") == "test"
    assert classify_path("src/foo.py") == "source"
    assert classify_path("README.md") == "documentation"
    assert classify_path("src/foo.py", ["src/*"]) == "generated"
    config = {"exclude_dirs": [], "exclude_files": [], "file_scope": "source"}
    assert excluded("tests/foo.py", config) and not excluded("src/foo.py", config)
