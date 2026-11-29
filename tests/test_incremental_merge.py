"""Test incremental merge behavior."""

import random

from contribution_analytics.github import merge_changed_records


def test_indexed_merge_matches_original_on_conflicts():
    """Verify indexed merge matches original on conflicts."""
    rng = random.Random(17)
    for _ in range(100):
        previous = [{"number": rng.randrange(1, 20), "id": rng.randrange(1, 20)} for _ in range(30)]
        changed = [{"number": rng.randrange(1, 20), "id": rng.randrange(1, 20)} for _ in range(10)]
        expected = {r["number"]: r for r in previous}
        for row in changed:
            expected = {n: old for n, old in expected.items() if old["id"] != row["id"] or n == row["number"]}
            expected[row["number"]] = row
        assert merge_changed_records(previous, changed) == [expected[n] for n in sorted(expected)]
