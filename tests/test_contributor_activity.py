"""Verify scoped activity counts, identity linking and missing-source semantics."""

from datetime import date

import pandas as pd
import pytest

from contribution_analytics.contributor_activity import (
    ActivitySource,
    activity_sources,
    available_logins,
    contributor_activity,
    noreply_logins,
)
from contribution_analytics.research import MetricContext


def observation(number, author, created_at="2025-01-02T01:00:00Z", *, merged=False, bot=False):
    """Return a normalized issue or pull observation."""
    return {
        "number": number,
        "author": author,
        "is_bot": bot,
        "state": "merged" if merged else "open",
        "created_at": created_at,
        "closed_at": "2025-01-03T01:00:00Z" if merged else None,
        "merged_at": "2025-01-03T01:00:00Z" if merged else None,
    }


def snapshot(records):
    """Build an available normalized population."""
    return {"state": "available", "reason": "fixture", "records": records}


def fixture_context(*, partial=False, enabled=True, deep=True, humans=True):
    """Build overlapping SHAs and GitHub identities with a local midnight boundary."""
    commits = pd.DataFrame(
        [
            ("a", "one", "Ada", "123+Ada-Dev@users.noreply.github.com", "2025-01-02T01:00:00Z"),
            ("b", "one", "Ada", "ada-dev@users.noreply.github.com", "2025-01-02T01:00:00Z"),
            ("a", "two", "Ada", "private@example.test", "2025-01-03T01:00:00Z"),
            ("a", "three", "Other", "ada-dev@example.test", "2025-01-02T01:00:00Z"),
        ],
        columns=["repo", "sha", "contributor", "author_email", "author_date"],
    )
    metadata = [
        {
            "name": "a",
            "churn_schema": 2,
            "github": {
                "issues": snapshot([observation(1, "ADA-DEV"), observation(2, "Other")]),
                "pulls": snapshot(
                    [
                        observation(1, "ada-dev", merged=True),
                        observation(2, "other", merged=True),
                        observation(3, "other", merged=True),
                        observation(4, "ada-dev"),
                    ]
                ),
            },
            "github_deep": {
                "pulls": [
                    {"number": 1, "review_state": "available", "reviewer_logins": ["ada-dev", "grace"]},
                    {"number": 2, "review_state": "available", "reviewer_logins": ["ADA-dev", "ada-dev", "ci[bot]"]},
                    {"number": 3, "review_state": "available", "reviewer_logins": ["second-account"]},
                ]
            },
        },
        {
            "name": "b",
            "churn_schema": 2,
            "github": {
                "issues": {"state": "unavailable", "reason": "offline"} if partial else snapshot([]),
                "pulls": snapshot([]),
            },
        },
    ]
    if partial:
        metadata[0]["github_deep"]["pulls"].pop()
    return MetricContext(
        commits,
        pd.DataFrame(),
        pd.DataFrame(),
        metadata,
        ["a", "b"],
        {"timezone": "America/Sao_Paulo", "github_enabled": enabled, "github_deep_enabled": deep},
        date(2025, 1, 1),
        date(2025, 1, 2),
        humans,
    )


def test_identity_suggestions_require_exact_noreply_addresses():
    """Never infer an identity by a matching display name or ordinary email prefix."""
    ctx = fixture_context()
    assert noreply_logins(ctx.commits, "Ada") == ["ada-dev"]
    assert noreply_logins(ctx.commits, "Other") == []
    assert noreply_logins(ctx.commits, None) == []
    assert noreply_logins(ctx.commits.drop(columns="author_email"), "Ada") == []


def test_activity_counts_deduplicate_and_respect_local_dates():
    """Count creation events and distinct reviewed merged PRs without self-review."""
    ctx = fixture_context()
    sources = activity_sources(ctx)
    assert "grace" in available_logins(sources) and "ci[bot]" not in available_logins(sources)
    result = contributor_activity(ctx, "Ada", ["ADA-DEV"], sources, ctx.start, ctx.end)
    assert result["count"].tolist() == [2, 1, 1, 2]
    assert result.coverage.eq("available").all()
    assert result.observed_share_pct.sum() == pytest.approx(100)
    first_day = contributor_activity(ctx, "Ada", ["ada-dev"], sources, ctx.start, ctx.start)
    assert first_day["count"].tolist() == [1, 0, 1, 2]
    last_day = contributor_activity(ctx, "Ada", ["ada-dev", "second-account"], sources, ctx.end, ctx.end)
    assert last_day["count"].tolist() == [1, 2, 0, 0]


def test_activity_partial_disabled_and_unlinked_are_not_zero():
    """Separate incomplete measurements, disabled collectors and unlinked GitHub accounts."""
    ctx = fixture_context(partial=True)
    sources = activity_sources(ctx)
    result = contributor_activity(ctx, "Ada", ["ada-dev"], sources, ctx.start, ctx.end)
    assert result.coverage.tolist() == ["available", "partial", "partial", "available"]
    assert result["count"].tolist() == [2, 1, 1, 2]
    unlinked = contributor_activity(ctx, "Ada", [], sources, ctx.start, ctx.end)
    assert unlinked["count"].iloc[1:].isna().all()
    assert unlinked.coverage.iloc[1:].eq("unlinked").all()
    github_only = contributor_activity(ctx, None, ["grace"], sources, ctx.start, ctx.end)
    assert pd.isna(github_only["count"].iloc[0]) and github_only["count"].iloc[1] == 1
    disabled = fixture_context(enabled=False)
    missing = contributor_activity(disabled, "Ada", ["ada-dev"], activity_sources(disabled), ctx.start, ctx.end)
    assert missing["count"].iloc[1:].isna().all()
    assert missing.coverage.iloc[1:].eq("unavailable").all()
    no_deep = fixture_context(deep=False)
    without_reviews = contributor_activity(no_deep, "Ada", ["ada-dev"], activity_sources(no_deep), ctx.start, ctx.end)
    assert pd.isna(without_reviews["count"].iloc[1]) and without_reviews["count"].iloc[2] == 1


def test_zero_activity_has_no_defined_percentage():
    """An observed zero is not missing, but zero total has no activity composition."""
    ctx = fixture_context()
    result = contributor_activity(ctx, "Ada", ["ada-dev"], activity_sources(ctx), date(2025, 2, 1), date(2025, 2, 1))
    assert result["count"].tolist() == [0, 0, 0, 0]
    assert result.observed_share_pct.isna().all()
    assert ActivitySource(pd.DataFrame(), ()).state == "unavailable"
    assert "ci[bot]" in available_logins(activity_sources(fixture_context(humans=False)))


def test_linked_accounts_do_not_count_reviews_on_each_others_prs():
    """A person with multiple linked accounts cannot be credited for reviewing their own PR."""
    ctx = fixture_context()
    sources = activity_sources(ctx)
    result = contributor_activity(ctx, "Ada", ["ada-dev", "other"], sources, ctx.start, ctx.end)
    assert result["count"].iloc[1] == 0
    ctx.metadata[0]["github"]["issues"]["records"].append(observation(9, "Unknown"))
    assert "unknown" not in available_logins(activity_sources(ctx))
