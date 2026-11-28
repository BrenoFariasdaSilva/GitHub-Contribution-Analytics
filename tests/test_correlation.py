"""Optional enrichment and association tests without live GitHub access."""
from datetime import date

import pandas as pd

from contribution_analytics import correlation
from contribution_analytics.rework import provenance_data


def test_enrichment_and_exact_match(monkeypatch):
    """An exact merge cohort joins PR size to observed rework; absent links remain missing."""
    t = 1735689600
    created, merged = "2024-12-31T00:00:00Z", "2025-01-01T00:00:00Z"
    snapshot = {"repository": "org/repo", "pulls": {"state": "available", "records": [
        {"number": 1, "state": "merged", "created_at": created, "merged_at": merged}]}}
    monkeypatch.setattr(correlation, "api_object", lambda _: {"additions": 10, "deletions": 2, "merge_commit_sha": "x"})
    monkeypatch.setattr(correlation, "api_pages", lambda _: [])
    deep = correlation.enrich_github(snapshot, True)
    assert deep["pulls"][0]["change_requests"] == 0
    metadata = [{"name": "a", "github_deep": deep, "rework": {"state": "available", "observed_at": t + 40 * 86400,
                 "events": [{"sha": "y", "at": t + 86400, "origin": "x", "origin_at": t, "path": "a", "lines": 2}],
                 "cohorts": [{"sha": "x", "at": t, "lines": 10}]}}]
    events, cohorts, coverage = provenance_data(metadata, ["a"])
    prs, _, bugs, _ = correlation.pr_correlations(metadata, ["a"], events, cohorts, coverage,
        pd.DataFrame(columns=["repo", "sha"]), date(2025, 1, 1), date(2025, 2, 1), "UTC")
    assert prs.pr_churn.iloc[0] == 12 and prs.rework_pct.iloc[0] == 20 and bugs.bug_issues_opened.iloc[0] == 0
    assert correlation.spearman_size_rework(prs)["spearman_rho"] is None


def test_spearman():
    """Correlation uses only matched nonconstant pairs and records sample size."""
    result = correlation.spearman_size_rework(pd.DataFrame({"pr_churn": [1, 2, 3, 4], "rework_pct": [3, 2, 1, None]}))
    assert result["matched_prs"] == 3 and result["spearman_rho"] == -1


def test_parallel_enrichment_matches_serial(monkeypatch):
    """Bounded parallel collection retains deterministic snapshot order and values."""
    snapshot = {"repository": "org/repo", "pulls": {"state": "available", "records": [
        {"number": n, "state": "merged", "created_at": "2024-12-31T00:00:00Z",
         "merged_at": "2025-01-01T00:00:00Z"} for n in range(1, 9)]}}
    monkeypatch.setattr(correlation, "api_object", lambda endpoint: {
        "additions": int(endpoint.rsplit("/", 1)[-1]), "deletions": 2})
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
