"""File-level ownership diversity aggregated without per-file Python group loops."""

import pandas as pd


def ownership_fragmentation(ctx) -> pd.DataFrame:
    """Weight each file diversity by its attributed line count."""
    rows = []
    for item in ctx.metadata:
        entry = item.get("ownership", {})
        if item["name"] not in ctx.repositories or entry.get("state") not in {"available", "partial"}:
            continue
        frame = pd.DataFrame(entry.get("records", []))
        if frame.empty:
            continue
        counts = frame.groupby(["path", "contributor"]).lines.sum()
        counts = counts[counts > 0]
        if counts.empty:
            continue
        totals = counts.groupby(level=0).sum()
        shares = counts / counts.groupby(level=0).transform("sum")
        diversity = 1 - shares.pow(2).groupby(level=0).sum()
        owners = counts.groupby(level=0).size()
        rows.append(
            {
                "repo": item["name"],
                "files": len(totals),
                "attributed_lines": int(totals.sum()),
                "multi_owner_files_pct": 100 * (owners > 1).mean(),
                "weighted_fragmentation": float((diversity * totals).sum() / totals.sum()),
            }
        )
    return pd.DataFrame(rows)
