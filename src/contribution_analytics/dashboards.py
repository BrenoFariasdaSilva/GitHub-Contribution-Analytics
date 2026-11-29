"""Dashboard composition over existing metric keys; no collection or calculation here."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Dashboard:
    """A collection of existing metric tables and explicit interpretation limits."""

    description: str
    metrics: tuple[str, ...]


DASHBOARDS: dict[str, Dashboard] = {
    'Engineering Knowledge Risk': Dashboard(
        'Current committed ownership and selected historical specialization are different populations. '
        'Bus factor is a line-attribution proxy, not evidence of individual expertise or personnel '
        'risk. ',
        (
            'bus_factor',
            'ownership_fragmentation',
            'ownership_distribution',
            'ownership_files',
            'contributor_specialization',
        ),
    ),
    'Contributor Lifecycle': Dashboard(
        'First-observed onboarding is bounded by the configured Git history scope. Retention is '
        'censored; contribution frequency and concentration are descriptive, not employee performance '
        'scores. ',
        (
            'contributor_lifecycle',
            'contributor_specialization',
            'shared_file_collaboration',
            'engineering_seasonality',
        ),
    ),
    'Pull Request Efficiency': Dashboard(
        'Uses merged-PR snapshots and submitted reviews. Missing review or size observations are not '
        'zeros; associations do not imply causation. Open and unmerged PRs are excluded from the paired '
        'metrics. ',
        (
            'pr_lifecycle',
            'pr_review_lifecycle',
            'pr_size_merge_latency',
            'pr_size_review_latency',
            'reviewer_concentration',
        ),
    ),
    'Predictive Repository Analytics': Dashboard(
        'Backlog extrapolation uses latest closure observations, not full reopen history. Control '
        'limits are trailing descriptive signals, not calibrated probabilities or causal forecasts. ',
        (
            'backlog_forecast',
            'process_control',
            'churn_anomalies',
            'kaplan_meier',
        ),
    ),
    'Maintainability and Technical Debt': Dashboard(
        'Python-only static analysis, code age and change concentration are proxies; no monetary '
        'technical-debt estimate or universal maintainability score is inferred. ',
        (
            'code_quality_summary',
            'code_quality_functions',
            'code_age_distribution',
            'change_size_distribution',
            'module_coupling',
            'ownership_fragmentation',
        ),
    ),
    'Software Delivery Performance': Dashboard(
        'Published releases, PR merge time and retained workflow runs are delivery proxies. Production '
        'deployments, change failure rate, recovery time and DORA lead time are not measured. ',
        (
            'release_cadence',
            'pr_lifecycle',
            'pr_review_lifecycle',
            'github_actions',
        ),
    ),
    'CI Performance and Reliability': Dashboard(
        'Retained latest-attempt workflow runs, not per-job/step data. Queue time is measured only for '
        'first attempts; elapsed time is a proxy; no flaky-test inference. ',
        (
            'github_actions',
        ),
    ),
    'Dependency Health': Dashboard(
        'Inventory evidence only: no resolved package graph, version freshness, license or '
        'vulnerability data. Files excluded in settings.yaml, including lockfiles, are not observable. '
        'Missing evidence is not healthy. ',
        (
            'dependency_inventory',
        ),
    ),
    'Test Quality and Coverage': Dashboard(
        'Test/source composition and Python documentation metrics are static proxies. Executed test '
        'counts, assertion quality, flaky tests and line/branch coverage require actual test artifacts. ',
        (
            'test_source_composition',
            'classified_loc',
            'code_quality_summary',
            'github_actions',
        ),
    ),
}
