"""Surviving-line concentration proxy for codebase knowledge risk."""

from collections import Counter

import pandas as pd


def bus_factor(ctx) -> pd.DataFrame:
    """Calculate a deterministic 50% ownership threshold, not actual personnel redundancy."""
    rows = []
    for item in ctx.metadata:
        entry = item.get("ownership", {})
        if item["name"] not in ctx.repositories or entry.get("state") not in {"available", "partial"}:
            continue
        counts = Counter()
        for row in entry.get("records", []):
            counts[row["contributor"]] += row["lines"]
        ranked = sorted((n for n in counts.values() if n > 0), reverse=True)
        total = sum(ranked)
        if not total:
            continue
        cumulative = 0
        rank = 0
        for count in ranked:
            rank += 1
            cumulative += count
            if 2 * cumulative >= total:
                break
        rows.append(
            {
                "repo": item["name"],
                "attributed_lines": total,
                "owners": len(ranked),
                "bus_factor_50": rank,
                "largest_owner_pct": 100 * ranked[0] / total,
            }
        )
    return pd.DataFrame(rows)
