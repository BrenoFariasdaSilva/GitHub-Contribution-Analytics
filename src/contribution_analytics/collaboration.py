"""Repository-local collaboration edges, not individual performance scores."""

from __future__ import annotations

from collections import Counter
from itertools import combinations

import pandas as pd


def shared_files(ctx) -> pd.DataFrame:
    """Count unique shared paths among contributors in selected file-change observations."""
    if not {"repo", "path", "contributor"}.issubset(ctx.files.columns):
        return pd.DataFrame()
    rows = []
    for repo, group in ctx.files.groupby("repo"):
        edges = Counter()
        for _, changes in group.groupby("path"):
            edges.update(combinations(sorted(set(changes.contributor.dropna())), 2))
        rows.extend(
            {"repo": repo, "contributor_a": a, "contributor_b": b, "shared_files": n}
            for (a, b), n in edges.most_common()
        )
    return pd.DataFrame(rows)


def review_network(ctx) -> pd.DataFrame:
    """Count distinct merged PRs reviewed by each reviewer for each PR author."""
    rows = []
    for item in ctx.metadata:
        if item["name"] not in ctx.repositories:
            continue
        deep = item.get("github_deep", {})
        if deep.get("state") not in {"available", "partial"}:
            continue
        authors = {r["number"]: r for r in item.get("github", {}).get("pulls", {}).get("records", [])}
        edges = Counter()
        for pr in deep.get("pulls", []):
            if pr.get("review_state") != "available" or "reviewer_logins" not in pr:
                continue
            if not ctx.start <= pd.Timestamp(pr["merged_at"]).tz_convert(ctx.timezone).date() <= ctx.end:
                continue
            author = authors.get(pr["number"])
            if not author or (ctx.humans_only and author["is_bot"]):
                continue
            edges.update(
                (reviewer, author["author"]) for reviewer in set(pr["reviewer_logins"]) if reviewer != author["author"]
            )
        rows.extend(
            {"repo": item["name"], "reviewer": reviewer, "pr_author": author, "reviewed_prs": count}
            for (reviewer, author), count in edges.most_common()
        )
    return pd.DataFrame(rows)
