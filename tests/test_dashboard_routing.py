"""Guard the section dispatch contract independently of optional UI runtime tests."""

import ast
from pathlib import Path


def test_composed_sections_do_not_render_configuration():
    """Every composed section must enter its own branch, not a configuration fallback."""
    tree = ast.parse((Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8"))
    dispatch = next(
        node
        for node in tree.body
        if isinstance(node, ast.If) and ast.unparse(node.test) == "page == 'Overview'"
    )
    branches = {}
    while True:
        branches[ast.unparse(dispatch.test)] = dispatch.body
        if not dispatch.orelse:
            break
        assert len(dispatch.orelse) == 1 and isinstance(dispatch.orelse[0], ast.If)
        dispatch = dispatch.orelse[0]
    assert "page == 'Configuration / Data Sources'" in branches
    assert "page in DASHBOARDS" in branches
    headings = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and ast.unparse(node.func) == "st.title"]
    assert len(headings) == 1
    assert ast.unparse(headings[0]) == "st.title(page_titles[page])"
