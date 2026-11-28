"""AST quality metrics separate nested functions."""
from contribution_analytics.code_quality import python_complexity


def test_nested_complexity():
    """Branches in nested functions are attributed only to the nested function."""
    rows = python_complexity("def outer(x):\n    if x and x > 1:\n        pass\n"
                             "    def inner(y):\n        if y:\n            pass\n")
    assert {row["function"]: row["complexity"] for row in rows} == {"outer": 3, "inner": 2}
