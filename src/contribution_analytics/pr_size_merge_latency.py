"""Paired PR size and latency observations from existing deep GitHub snapshots."""
import pandas as pd


def paired_prs(ctx, *, review: bool = False) -> pd.DataFrame:
    """Collect only valid pairs; missing reviews or sizes are never replaced by zero."""
    rows = []
    for item in ctx.metadata:
        if item["name"] not in ctx.repositories:
            continue
        snapshot = item.get("github", {}).get("pulls", {})
        deep = item.get("github_deep", {})
        if snapshot.get("state") != "available" or deep.get("state") not in {"available", "partial"}:
            continue
        authors = {row["number"]: row for row in snapshot.get("records", [])}
        for pr in deep.get("pulls", []):
            source = authors.get(pr["number"])
            if source is None or (ctx.humans_only and source["is_bot"]):
                continue
            merged = pd.Timestamp(pr["merged_at"])
            if not ctx.start <= merged.tz_convert(ctx.timezone).date() <= ctx.end:
                continue
            add, delete = pr.get("additions"), pr.get("deletions")
            if add is None or delete is None or min(add, delete) < 0:
                continue
            if review:
                if pr.get("review_state") != "available":
                    continue
                latency = pr.get("first_review_hours")
            else:
                latency = (merged - pd.Timestamp(pr["created_at"])).total_seconds() / 3600
            if latency is None or not 0 <= latency < float("inf"):
                continue
            rows.append({"repo": item["name"], "number": pr["number"], "churn": add + delete,
                         "latency_hours": latency})
    result = pd.DataFrame(rows)
    if result.empty:
        return result
    # Pearson correlation of average ranks is Spearman, without an optional SciPy dependency.
    result["paired_n"] = result.groupby("repo").number.transform("size")
    correlations = {}
    for repo, group in result.groupby("repo"):
        ranks = group[["churn", "latency_hours"]].rank()
        correlations[repo] = (ranks.churn.corr(ranks.latency_hours) if len(ranks) >= 3
                              and ranks.churn.nunique() > 1 and ranks.latency_hours.nunique() > 1 else None)
    result["spearman_rho"] = result.repo.map(correlations)
    return result


def pr_size_merge_latency(ctx) -> pd.DataFrame:
    """Return paired merge duration observations and descriptive association."""
    return paired_prs(ctx)
