"""Source/test composition evidence from existing path classification."""

import pandas as pd


def test_source_composition(ctx) -> pd.DataFrame:
    """Keep test-to-source ratio undefined when source lines are absent."""
    data = ctx.loc
    if data.empty or not {"repo", "path", "file_category", "physical_loc"}.issubset(data):
        return pd.DataFrame()
    rows = []
    for repo, group in data.groupby("repo"):
        source = group[group.file_category.eq("source")]
        tests = group[group.file_category.eq("test")]
        source_lines, test_lines = source.physical_loc.sum(), tests.physical_loc.sum()
        rows.append(
            {
                "repo": repo,
                "source_files": source.path.nunique(),
                "test_files": tests.path.nunique(),
                "source_loc": int(source_lines),
                "test_loc": int(test_lines),
                "test_to_source_loc_pct": 100 * test_lines / source_lines if source_lines else None,
            }
        )
    return pd.DataFrame(rows)
