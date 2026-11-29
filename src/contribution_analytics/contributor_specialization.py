"""Contributor directory specialization from selected file-change observations."""

import pandas as pd


def contributor_specialization(ctx) -> pd.DataFrame:
    """Calculate concentration over distinct repository/contributor/commit/directory touches."""
    data = ctx.files
    columns = ["repo", "contributor", "sha", "directory"]
    if data.empty or not set(columns).issubset(data.columns):
        return pd.DataFrame()
    if "is_merge" in data:
        data = data[~data.is_merge.astype(bool)]
    data = data[columns].dropna(subset=["repo", "contributor", "sha"]).copy()
    data["directory"] = data.directory.fillna(".").replace("", ".")
    counts = data.drop_duplicates().groupby(["repo", "contributor", "directory"], as_index=False).size()
    keys = ["repo", "contributor"]
    counts["total_touches"] = counts.groupby(keys)["size"].transform("sum")
    counts["share"] = counts["size"] / counts.total_touches
    counts["hhi"] = counts.share.pow(2).groupby([counts.repo, counts.contributor]).transform("sum")
    counts["directories"] = counts.groupby(keys).directory.transform("size")
    result = counts.sort_values([*keys, "size", "directory"], ascending=[True, True, False, True])
    result = result.drop_duplicates(keys).rename(columns={"directory": "dominant_directory"}).copy()
    result["dominant_share_pct"] = 100 * result.share
    result["effective_directories"] = 1 / result.hhi
    return result[
        [
            *keys,
            "total_touches",
            "directories",
            "dominant_directory",
            "dominant_share_pct",
            "hhi",
            "effective_directories",
        ]
    ]
