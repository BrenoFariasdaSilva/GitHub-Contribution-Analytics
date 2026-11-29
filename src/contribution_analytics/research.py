"""Shared definitions and execution contract for reproducible research tables."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date

import pandas as pd

from contribution_analytics.actions import action_metrics
from contribution_analytics.anomalies import churn_anomalies
from contribution_analytics.backlog_forecast import backlog_forecast
from contribution_analytics.bus_factor import bus_factor
from contribution_analytics.change_size import change_sizes
from contribution_analytics.code_age_distribution import code_age_distribution
from contribution_analytics.code_quality import quality_functions, quality_summary
from contribution_analytics.collaboration import review_network, shared_files
from contribution_analytics.contributor_lifecycle import contributor_lifecycle
from contribution_analytics.contributor_specialization import contributor_specialization
from contribution_analytics.coupling import module_coupling, temporal_coupling
from contribution_analytics.dependency_inventory import dependency_inventory
from contribution_analytics.engineering_seasonality import engineering_seasonality
from contribution_analytics.feature_status import missing_settings
from contribution_analytics.file_classification import classified_loc
from contribution_analytics.kaplan_meier import kaplan_meier
from contribution_analytics.lifecycle import issue_lifecycle, pr_lifecycle, pr_review_lifecycle
from contribution_analytics.ownership import ownership_files, ownership_rows
from contribution_analytics.ownership_fragmentation import ownership_fragmentation
from contribution_analytics.pr_size_merge_latency import pr_size_merge_latency
from contribution_analytics.pr_size_review_latency import pr_size_review_latency
from contribution_analytics.process_control import process_control
from contribution_analytics.release_cadence import release_cadence
from contribution_analytics.reviewer_concentration import reviewer_concentration
from contribution_analytics.test_source_composition import test_source_composition


@dataclass(frozen=True)
class MetricContext:
    """Explicit inputs and selected population shared by UI and exports."""

    commits: pd.DataFrame
    files: pd.DataFrame
    loc: pd.DataFrame
    metadata: list[dict]
    repositories: list[str]
    config: dict
    start: date
    end: date
    humans_only: bool = False
    history: pd.DataFrame | None = None

    @property
    def timezone(self) -> str:
        """Configured calendar timezone."""
        return str(self.config["timezone"])


@dataclass(frozen=True)
class MetricSpec:
    """Definition, scope, prerequisites and calculation of one metric table."""

    key: str
    title: str
    page: str
    definition: str
    scope: str
    calculate: Callable[[MetricContext], pd.DataFrame]
    requires: tuple[str, ...] = ()
    source: str = "Git"
    coverage_key: str | None = None
    chart: tuple[str, str] | None = None


SPECS: tuple[MetricSpec, ...] = (
    MetricSpec(
        "test_source_composition",
        "Test and source composition",
        "Lines of Code",
        "Heuristically classified test/source files and physical lines, with test-to-source LoC ratio.",
        "Current readable tracked paths; not test execution, assertion quality, or coverage percentage.",
        test_source_composition,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=("repo", "test_to_source_loc_pct"),
    ),
    MetricSpec(
        "dependency_inventory",
        "Dependency manifest inventory",
        "Files and Modules",
        "Current readable tracked paths matching known dependency manifests or lockfile names.",
        "Current configured file scope; excluded files are invisible; no package resolution or vulnerability scan.",
        dependency_inventory,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=None,
    ),
    MetricSpec(
        "release_cadence",
        "Published release cadence",
        "Code Evolution",
        "Published non-draft releases per local calendar month; release events are not deployment events.",
        "Selected dates; all GitHub release authors; only repositories with successful release collection.",
        release_cadence,
        requires=("github_enabled", "github_deep_enabled"),
        source="GitHub",
        coverage_key="github_deep.releases_coverage",
        chart=("month", "published_releases"),
    ),
    MetricSpec(
        "engineering_seasonality",
        "Engineering seasonality",
        "Commit Patterns",
        "Commit counts and share by local weekday and hour; distinct repository/SHA observations.",
        "Selected authored dates, time zone, contributor and bot filters; descriptive calendar pattern.",
        engineering_seasonality,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=None,
    ),
    MetricSpec(
        "contributor_specialization",
        "Contributor specialization",
        "Contributor Insights",
        "HHI of distinct ordinary commit-directory touches, with dominant directory and effective directory count.",
        "Selected Git file changes; each directory touched in a commit counts once; no expertise inference.",
        contributor_specialization,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=("contributor", "hhi"),
    ),
    MetricSpec(
        "code_age_distribution",
        "Code age distribution",
        "Code Evolution",
        "Surviving first-parent introduced lines grouped by age at selected end or observation cutoff.",
        "All introduction cohorts before cutoff; ignores selected start, contributor and bot filters.",
        code_age_distribution,
        requires=("rework_enabled",),
        source="Git",
        coverage_key="rework",
        chart=("age_bucket", "surviving_lines"),
    ),
    MetricSpec(
        "pr_size_review_latency",
        "PR size versus review latency",
        "Pull Requests",
        "Per-PR churn and hours from creation to first submitted review; repository Spearman rank association.",
        "Merged PRs in selected dates; only measured sizes and reviews; unreviewed PRs excluded.",
        pr_size_review_latency,
        requires=("github_enabled", "github_deep_enabled"),
        source="GitHub",
        coverage_key="github_deep.review_pairs_coverage",
        chart=("churn", "latency_hours"),
    ),
    MetricSpec(
        "pr_size_merge_latency",
        "PR size versus merge latency",
        "Pull Requests",
        "Per-PR churn and elapsed hours from creation to merge; repository Spearman rank association.",
        "Merged PRs in selected dates with measured size; bot filter on PR authors; Git author selection ignored.",
        pr_size_merge_latency,
        requires=("github_enabled", "github_deep_enabled"),
        source="GitHub",
        coverage_key="github_deep.details_coverage",
        chart=("churn", "latency_hours"),
    ),
    MetricSpec(
        "process_control",
        "Statistical process control",
        "Churn & Rework",
        "Weekly ordinary churn versus trailing eight complete weeks mean plus/minus three sample SD.",
        "Monday–Sunday full weeks, including zero weeks; descriptive signal, not calibrated control limits.",
        process_control,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=("week", "churn"),
    ),
    MetricSpec(
        "backlog_forecast",
        "Issue backlog forecasting",
        "Issues",
        "Four-week nonnegative projection from average net issue openings over eight complete weeks.",
        "Latest closure snapshot reconstruction, not a reopen timeline; bot filter on issue authors; no CI.",
        backlog_forecast,
        requires=("github_enabled",),
        source="GitHub",
        coverage_key="github.issues",
        chart=("forecast_date", "projected_backlog"),
    ),
    MetricSpec(
        "reviewer_concentration",
        "Reviewer workload concentration",
        "Collaboration",
        "HHI and per-reviewer share of distinct reviewer/merged-PR pairs; excludes self-review.",
        "Merged PRs in period; bot filter applies to PR authors; Git contributor selection ignored.",
        reviewer_concentration,
        requires=("github_enabled", "github_deep_enabled"),
        source="GitHub",
        coverage_key="github_deep.review_identity",
        chart=("reviewer", "share_pct"),
    ),
    MetricSpec(
        "ownership_fragmentation",
        "Code ownership fragmentation",
        "Code Ownership",
        "Line-weighted mean file diversity (1 minus HHI), and fraction of files with multiple owners.",
        "Current default-ref attributed lines; ignores date, contributor and bot filters.",
        ownership_fragmentation,
        requires=("ownership_enabled",),
        source="Git",
        coverage_key="ownership",
        chart=("repo", "weighted_fragmentation"),
    ),
    MetricSpec(
        "contributor_lifecycle",
        "Contributor onboarding and retention",
        "Contributors",
        "Monthly first-observed cohorts and 30-day retention: a later active day within 30 days of first activity.",
        "Selected active contributors; first observed in collected Git history; incomplete 30-day follow-up excluded.",
        contributor_lifecycle,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=("month", "onboarded"),
    ),
    MetricSpec(
        "bus_factor",
        "Codebase bus factor",
        "Code Ownership",
        "Minimum ranked owners whose attributed surviving lines reach 50% of measured lines.",
        "Current committed default ref; proxy for knowledge risk; ignores date, author and bot filters.",
        bus_factor,
        requires=("ownership_enabled",),
        source="Git",
        coverage_key="ownership",
        chart=("repo", "bus_factor_50"),
    ),
    MetricSpec(
        "classified_loc",
        "Current file categories",
        "Lines of Code",
        "Physical LoC and distinct paths by heuristic file class.",
        "Current readable tracked files; selected repository scope",
        classified_loc,
        chart=("file_category", "physical_loc"),
    ),
    MetricSpec(
        "code_quality_functions",
        "Python function complexity",
        "Code Quality",
        "Explicit Python AST decisions + 1; nested definitions counted independently.",
        "Current committed default-ref Python files; not general multi-language analysis",
        quality_functions,
        requires=("code_quality_enabled",),
        source="Git",
        coverage_key="quality",
        chart=None,
    ),
    MetricSpec(
        "code_quality_summary",
        "Python static quality summary",
        "Code Quality",
        "AST decision complexity, function length and docstring coverage; Python only.",
        "Current committed default-ref Python source; ignores date, author and bot filters",
        quality_summary,
        requires=("code_quality_enabled",),
        source="Git",
        coverage_key="quality",
        chart=("repo", "p95_complexity"),
    ),
    MetricSpec(
        "github_actions",
        "Workflow reliability and reruns",
        "CI / CD",
        "Latest success/failure/timeout share, rerun share, queue and elapsed-time proxies.",
        "Retained runs created in period; latest attempt; ignores author and bot filters",
        action_metrics,
        requires=("github_enabled", "github_actions_enabled"),
        source="GitHub",
        coverage_key="actions",
        chart=("workflow_id", "success_pct"),
    ),
    MetricSpec(
        "ownership_files",
        "File-level ownership concentration",
        "Code Ownership",
        "Primary attributed contributor, contributor count and HHI per file.",
        "Current committed default ref; ignores date, contributor and bot filters",
        ownership_files,
        requires=("ownership_enabled",),
        source="Git",
        coverage_key="ownership",
        chart=None,
    ),
    MetricSpec(
        "ownership_distribution",
        "Surviving-line ownership distribution",
        "Code Ownership",
        "Attributed lines, shares, HHI and cumulative concentration.",
        "Current default ref; ignores date/author/bot filters; not architectural ownership",
        ownership_rows,
        requires=("ownership_enabled",),
        source="Git",
        coverage_key="ownership",
        chart=("contributor", "share_pct"),
    ),
    MetricSpec(
        "review_network",
        "PR review network",
        "Collaboration",
        "Directed reviewer-to-PR-author edges weighted by distinct merged PRs.",
        "Merged PRs in period; Git author filter ignored; bot filter applies to PR authors",
        review_network,
        requires=("github_enabled", "github_deep_enabled"),
        source="GitHub",
        coverage_key="github_deep.review_identity",
        chart=None,
    ),
    MetricSpec(
        "shared_file_collaboration",
        "Shared-file collaboration",
        "Collaboration",
        "Unique paths changed by each contributor pair.",
        "Selected repository file changes; no identity inference",
        shared_files,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=None,
    ),
    MetricSpec(
        "kaplan_meier",
        "Kaplan–Meier line survival",
        "Churn & Rework",
        "Product of (1 - removals / at-risk lines) with right censoring; no independence-based CI.",
        "First-parent cohort until selected end or snapshot; ignores author/bot filters",
        kaplan_meier,
        requires=("rework_enabled",),
        source="Git",
        coverage_key="rework",
        chart=("age_days", "survival"),
    ),
    MetricSpec(
        "churn_anomalies",
        "Weekly churn anomalies",
        "Churn & Rework",
        "Trailing eight-week median and MAD; robust z-score threshold 3.5; zero MAD is undefined.",
        "Complete weeks in selected ordinary-commit dates; no look-ahead",
        churn_anomalies,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=("week", "churn"),
    ),
    MetricSpec(
        "module_coupling",
        "Temporal module coupling",
        "Files and Modules",
        "Co-change, Jaccard and conditional probabilities at directory level.",
        "Selected ordinary commits; exclude commits touching over 100 directories",
        module_coupling,
    ),
    MetricSpec(
        "temporal_coupling",
        "Temporal file coupling",
        "Files and Modules",
        "Co-change count, Jaccard and conditional probabilities; minimum support two.",
        "Ordinary commits; exclude commits touching over 100 paths; repository-local",
        temporal_coupling,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=None,
    ),
    MetricSpec(
        "pr_review_lifecycle",
        "Pull request review lifecycle",
        "Pull Requests",
        "PR size, submitted review and approval duration quantiles with coverage counts.",
        "Merged PRs only; latest approvals are observations, not policy approval state",
        pr_review_lifecycle,
        requires=("github_enabled", "github_deep_enabled"),
        source="GitHub",
        coverage_key="github_deep",
        chart=("repo", "first_review_median_hours"),
    ),
    MetricSpec(
        "pr_lifecycle",
        "Pull request lifecycle",
        "Pull Requests",
        "Merge-cycle quantiles, resolved PR merge share, and current open age.",
        "Resolution events selected; current open age at snapshot; ignores Git author filter",
        pr_lifecycle,
        requires=("github_enabled",),
        source="GitHub",
        coverage_key="github.pulls",
        chart=("repo", "merge_cycle_median_hours"),
    ),
    MetricSpec(
        "issue_lifecycle",
        "Issue lifecycle and backlog age",
        "Issues",
        "Latest closure duration quantiles, opening/closure counts and current open age.",
        "Closure dates selected; open age at snapshot; ignores Git author filter",
        issue_lifecycle,
        requires=("github_enabled",),
        source="GitHub",
        coverage_key="github.issues",
        chart=("repo", "resolution_median_hours"),
    ),
    MetricSpec(
        "change_size_distribution",
        "Change-size distribution",
        "Git Commits",
        "Ordinary additions + deletions; linear quantiles and file entropy.",
        "Selected commits; 500-line large-change threshold",
        change_sizes,
        requires=(),
        source="Git",
        coverage_key=None,
        chart=("repo", "p90_churn"),
    ),
)

# Legacy families remain defined here as well as their detailed README formulae.
CORE_DEFINITIONS = (
    (
        "Cross-project contributor overlap",
        "Pairwise Jaccard of exact normalized Git identities.",
        "Independent common date and bot policy across project tabs; requires complete history.",
    ),
    ("Commit activity", "Distinct SHAs; ordinary churn uses repository/SHA observations.", "Authored Git dates"),
    ("Physical LoC", "Readable tracked text lines, including blanks/comments.", "Current working tree"),
    ("Churn", "Additions + deletions; ordinary non-merge commits.", "Selected Git history"),
    ("Relative churn", "Churn / reference LoC; undefined for zero denominator.", "Current or first-parent scope"),
    ("Churn concentration", "Sum of squared repository shares (HHI).", "Selected repository observations"),
    ("Recent rework", "Recent removed lines / all removed lines.", "Default-ref first-parent provenance"),
    (
        "Mature survival",
        "Surviving lines / introductions with complete horizon.",
        "Default-ref first-parent provenance",
    ),
    ("GitHub activity", "Opened, latest closure and merge events.", "Authenticated API snapshot"),
    ("PR correlation", "Spearman association of PR size and mature-cohort rework.", "Exact merge SHA match"),
)


def definitions() -> pd.DataFrame:
    """Describe available metric families without claiming availability."""
    rows = [
        {"metric": name, "definition": formula, "scope": scope, "source": "Existing analytics"}
        for name, formula, scope in CORE_DEFINITIONS
    ]
    rows.extend(
        {
            "metric": spec.title,
            "definition": spec.definition,
            "scope": spec.scope,
            "source": spec.source,
            "requires": ", ".join(spec.requires),
        }
        for spec in SPECS
    )
    return pd.DataFrame(rows)


def collection_coverage(ctx: MetricContext, key: str) -> pd.DataFrame:
    """Distinguish missing cache, disabled collector, failed and available repository snapshots."""
    by_repo = {item["name"]: item for item in ctx.metadata}
    rows = []
    for repo in ctx.repositories:
        entry = by_repo.get(repo, {})
        fetched = None
        if key.startswith("github_deep.") and key.endswith("_coverage"):
            deep = entry.get("github_deep", {})
            sources = {r["source"]: r for r in deep.get("coverage", [])}
            requested = {
                "releases_coverage": ("releases",),
                "details_coverage": ("PR details",),
                "review_pairs_coverage": ("PR details", "PR reviews"),
            }[key.split(".")[-1]]
            states = [sources.get(source, {}).get("state", "not collected") for source in requested]
            state = (
                "available"
                if all(s == "available" for s in states)
                else "partial"
                if any(s in {"available", "partial"} for s in states)
                else "not collected"
            )
            # Without both measurements there can be no valid review-latency pair.
            if len(requested) > 1 and any(s not in {"available", "partial"} for s in states):
                state = "unavailable"
            rows.append(
                {
                    "repo": repo,
                    "state": state,
                    "reason": "; ".join(
                        f"{source}: {status}" for source, status in zip(requested, states, strict=True)
                    ),
                    "fetched_at": deep.get("fetched_at"),
                }
            )
            continue
        for part in key.split("."):
            fetched = entry.get("fetched_at", fetched)
            entry = entry.get(part, {})
        rows.append(
            {
                "repo": repo,
                "state": entry.get("state", "not collected"),
                "reason": entry.get("reason", "Run make analyze to refresh."),
                "fetched_at": entry.get("fetched_at", entry.get("observed_at", fetched)),
            }
        )
    return pd.DataFrame(rows, columns=["repo", "state", "reason", "fetched_at"])


def history_coverage(ctx: MetricContext) -> pd.DataFrame:
    """Ordinary history metrics require the exclusion-aware cache schema."""
    by_repo = {item["name"]: item for item in ctx.metadata}
    rows = []
    for repo in ctx.repositories:
        entry = by_repo.get(repo, {})
        collected = entry.get("churn_schema") == 2
        partial = entry.get("is_shallow") or str(entry.get("cache_status", "")).startswith("stale")
        state = "partial" if collected and partial else "available" if collected else "not collected"
        rows.append(
            {
                "repo": repo,
                "state": state,
                "reason": "Shallow or stale history"
                if partial
                else ("Exclusion-aware history" if collected else "Run make analyze to rebuild the history cache."),
                "fetched_at": entry.get("analyzed_at"),
            }
        )
    return pd.DataFrame(rows, columns=["repo", "state", "reason", "fetched_at"])


def table_state(ctx: MetricContext, spec: MetricSpec) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Return table, repository coverage and state without converting missing values to zero."""
    if missing_settings(ctx.config, spec.requires):
        return pd.DataFrame(), pd.DataFrame(), "disabled"
    coverage = collection_coverage(ctx, spec.coverage_key) if spec.coverage_key else history_coverage(ctx)
    if not coverage.empty and not coverage.state.isin(["available", "partial"]).any():
        return pd.DataFrame(), coverage, "unavailable"
    if spec.coverage_key is None:
        available = coverage.loc[coverage.state.isin(["available", "partial"]), "repo"].tolist()
        ctx = replace(
            ctx,
            repositories=available,
            commits=ctx.commits[ctx.commits.repo.isin(available)],
            files=ctx.files[ctx.files.repo.isin(available)] if "repo" in ctx.files else ctx.files,
            loc=ctx.loc[ctx.loc.repo.isin(available)] if "repo" in ctx.loc else ctx.loc,
        )
    if spec.coverage_key and spec.coverage_key.endswith("_coverage") and not coverage.empty:
        available = coverage.loc[coverage.state.isin(["available", "partial"]), "repo"].tolist()
        ctx = replace(ctx, repositories=available)
    table = spec.calculate(ctx)
    state = (
        "partial"
        if not coverage.empty and not coverage.state.eq("available").all()
        else ("no observations" if table.empty else "available")
    )
    return table, coverage, state


def research_tables(ctx: MetricContext) -> dict[str, pd.DataFrame]:
    """Export the same definitions, coverage and calculations as the dashboard."""
    tables = {"metric_definitions": definitions()}
    states = []
    for spec in SPECS:
        table, coverage, state = table_state(ctx, spec)
        tables[spec.key] = table
        tables[f"{spec.key}_coverage"] = coverage
        states.append({"metric": spec.key, "state": state})
    tables["research_metric_states"] = pd.DataFrame(states, columns=["metric", "state"])
    return tables
