"""Optional enrichment and association tests without live GitHub access."""

from datetime import date

import pandas as pd

from contribution_analytics import correlation
from contribution_analytics.rework import provenance_data


def test_enrichment_and_exact_match(monkeypatch):
    """An exact merge cohort joins PR size to observed rework; absent links remain missing."""
    t = 1735689600
    created, merged = "2024-12-31T00:00:00Z", "2025-01-01T00:00:00Z"
    snapshot = {
        "repository": "org/repo",
        "pulls": {
            "state": "available",
            "records": [{"number": 1, "state": "merged", "created_at": created, "merged_at": merged}],
        },
    }
    monkeypatch.setattr(correlation, "api_object", lambda _: {"additions": 10, "deletions": 2, "merge_commit_sha": "x"})
    monkeypatch.setattr(correlation, "api_pages", lambda _: [])
    deep = correlation.enrich_github(snapshot, True)
    assert deep["pulls"][0]["change_requests"] == 0
    metadata = [
        {
            "name": "a",
            "github_deep": deep,
            "rework": {
                "state": "available",
                "observed_at": t + 40 * 86400,
                "events": [{"sha": "y", "at": t + 86400, "origin": "x", "origin_at": t, "path": "a", "lines": 2}],
                "cohorts": [{"sha": "x", "at": t, "lines": 10}],
            },
        }
    ]
    events, cohorts, coverage = provenance_data(metadata, ["a"])
    prs, _, bugs, _ = correlation.pr_correlations(
        metadata,
        ["a"],
        events,
        cohorts,
        coverage,
        pd.DataFrame(columns=["repo", "sha"]),
        date(2025, 1, 1),
        date(2025, 2, 1),
        "UTC",
    )
    assert prs.pr_churn.iloc[0] == 12 and prs.rework_pct.iloc[0] == 20 and bugs.bug_issues_opened.iloc[0] == 0
    assert correlation.spearman_size_rework(prs)["spearman_rho"] is None


def test_spearman():
    """Correlation uses only matched nonconstant pairs and records sample size."""
    result = correlation.spearman_size_rework(pd.DataFrame({"pr_churn": [1, 2, 3, 4], "rework_pct": [3, 2, 1, None]}))
    assert result["matched_prs"] == 3 and result["spearman_rho"] == -1


def test_parallel_enrichment_matches_serial(monkeypatch):
    """Bounded parallel collection retains deterministic snapshot order and values."""
    snapshot = {
        "repository": "org/repo",
        "pulls": {
            "state": "available",
            "records": [
                {
                    "number": n,
                    "state": "merged",
                    "created_at": "2024-12-31T00:00:00Z",
                    "merged_at": "2025-01-01T00:00:00Z",
                }
                for n in range(1, 9)
            ],
        },
    }
    monkeypatch.setattr(
        correlation, "api_object", lambda endpoint: {"additions": int(endpoint.rsplit("/", 1)[-1]), "deletions": 2}
    )
    monkeypatch.setattr(correlation, "api_pages", lambda _: [])
    serial = correlation.enrich_github(snapshot, True)
    parallel = correlation.enrich_github(snapshot, True, workers=3)
    for result in (serial, parallel):
        result.pop("fetched_at")
        for row in result["pulls"]:
            row.pop("detail_collected_at")
        for coverage in result["coverage"]:
            coverage.pop("oldest_observation", None)
    assert serial == parallel


def test_indexed_associations_respect_repository_and_window():
    """Shared SHAs, immature cohorts, late removals and out-of-window reverts remain distinct."""
    t = 1735689600
    merged = "2025-01-01T00:00:00Z"
    prs = [
        {"number": n, "created_at": merged, "merged_at": merged, "merge_sha": sha, "additions": 5, "deletions": 1}
        for n, sha in [(1, "same"), (2, "immature"), (3, "missing")]
    ]
    metadata = []
    for name, count in [("a", 10), ("b", 20)]:
        metadata.append(
            {
                "name": name,
                "github_deep": {"state": "available", "pulls": prs},
                "rework": {
                    "state": "available",
                    "observed_at": t + 40 * 86400,
                    "cohorts": [
                        {"sha": "same", "at": t, "lines": count},
                        {"sha": "immature", "at": t + 30 * 86400, "lines": 5},
                    ],
                    "events": [
                        {
                            "sha": "z",
                            "at": t + offset * 86400,
                            "origin": "same",
                            "origin_at": t,
                            "path": "a",
                            "lines": 2,
                        }
                        for offset in (1, 22)
                    ],
                },
            }
        )
    events, cohorts, coverage = provenance_data(metadata, ["a", "b"])
    commits = pd.DataFrame(
        [
            {"repo": name, "sha": sha, "reverts_sha": target, "committer_date": stamp}
            for name, sha, target, stamp in [
                ("a", "same", "", merged),
                ("a", "undo", "same", "2025-01-02T00:00:00Z"),
                ("b", "same", "", merged),
                ("b", "late", "same", "2025-03-01T00:00:00Z"),
            ]
        ]
    )
    rows, _, _, _ = correlation.pr_correlations(
        metadata, ["a", "b"], events, cohorts, coverage, commits, date(2025, 1, 1), date(2025, 2, 1), "UTC"
    )
    assert rows[rows.number.eq(1)].rework_pct.tolist() == [20.0, 10.0]
    assert rows[rows.number.eq(1)].explicit_revert_observed.tolist() == [True, False]
    assert rows[rows.number.isin([2, 3])].rework_pct.isna().all()


def test_graphql_batch_falls_back_for_incomplete_reviews(monkeypatch):
    """Complete GraphQL results match REST; a truncated connection uses full REST pagination."""
    created, merged = "2024-12-31T00:00:00Z", "2025-01-01T00:00:00Z"
    prs = [
        {"number": n, "state": "merged", "created_at": created, "merged_at": merged, "updated_at": merged}
        for n in (1, 2)
    ]
    node = {
        "number": 1,
        "createdAt": created,
        "mergedAt": merged,
        "updatedAt": merged,
        "additions": 5,
        "deletions": 1,
        "mergeCommit": {"oid": "sha"},
        "reviews": {
            "totalCount": 1,
            "pageInfo": {"hasNextPage": False},
            "nodes": [{"id": "r", "submittedAt": merged, "state": "APPROVED", "author": {"login": "alice"}}],
        },
    }
    second = {**node, "number": 2, "reviews": {**node["reviews"], "pageInfo": {"hasNextPage": True}}}
    monkeypatch.setattr(correlation, "graphql", lambda _: {"repository": {"p0": node, "p1": second}})
    monkeypatch.setattr(
        correlation, "api_object", lambda _: {"additions": 5, "deletions": 1, "merge_commit_sha": "sha"}
    )
    monkeypatch.setattr(
        correlation,
        "api_pages",
        lambda endpoint: (
            [{"id": 1, "submitted_at": merged, "state": "APPROVED", "user": {"login": "alice"}}]
            if "/reviews?" in endpoint
            else []
        ),
    )
    batch = correlation.collect_batch("org/repo", list(enumerate(prs)))
    assert list(batch) == [0]
    snapshot = {"repository": "org/repo", "pulls": {"state": "available", "records": prs}}
    result = correlation.enrich_github(snapshot, True, batch_size=2)
    expected = [correlation.collect_pr("org/repo", pr) for pr in prs]
    for actual, reference in zip(result["pulls"], expected, strict=True):
        actual.pop("detail_collected_at")
        reference.pop("detail_collected_at")
        assert actual == reference


def test_bug_snapshot_avoids_redundant_api_call(monkeypatch):
    """Complete issue labels produce identical bug records without a separate REST request."""
    stamp = "2025-01-01T00:00:00+00:00"
    snapshot = {
        "repository": "org/repo",
        "pulls": {"state": "available", "records": []},
        "issues": {
            "state": "available",
            "records": [
                {"number": 1, "created_at": stamp, "bug_label": True},
                {"number": 2, "created_at": stamp, "bug_label": False},
            ],
        },
    }
    calls = []

    def pages(endpoint):
        """Capture calls and emulate the legacy bug-filtered endpoint."""
        calls.append(endpoint)
        return [{"number": 1, "created_at": stamp}] if "labels=bug" in endpoint else []

    monkeypatch.setattr(correlation, "api_pages", pages)
    result = correlation.enrich_github(snapshot, True)
    assert len(calls) == 1 and "releases" in calls[0]
    assert result["bugs"] == [{"number": 1, "created_at": stamp}]
    snapshot["issues"]["records"][0].pop("bug_label")
    fallback = correlation.enrich_github(snapshot, True)
    assert result["bugs"] == fallback["bugs"]
    assert any("labels=bug" in call for call in calls)
