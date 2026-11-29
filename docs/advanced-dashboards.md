# Extended engineering analytics

The twelve requested metrics consume existing Git history, ownership, provenance, issue, PR and review snapshots.
They never make an additional GitHub API request. The same registry powers the new pages, existing pages,
metric definitions, CSV and JSON exports. Cross-project overlap is calculated under the independent common
period and bot policy on Project Comparison and is exported under `exports/comparison/` for configured tabs.

| Metric | Definition | Existing settings required |
| --- | --- | --- |
| Codebase bus factor | Minimum ranked owners covering at least 50% of attributed surviving lines | `ownership_enabled` |
| Onboarding / retention | First observed Git activity; return on another day in the first 30 days; censor incomplete cohorts | Git history |
| Ownership fragmentation | Line-weighted 1 − HHI across files; multi-owner file share | `ownership_enabled` |
| Reviewer concentration | Distinct reviewer/merged PR pairs, excluding self-review; HHI | `github_enabled`, `github_deep_enabled` |
| Backlog forecasting | Eight full Monday–Sunday weeks' net latest openings/closures; four-week linear projection | `github_enabled` |
| Statistical process control | Eight trailing complete weeks of ordinary churn; mean ± 3 sample SD | Git history |
| PR size versus merge latency | Additions + deletions; creation-to-merge hours; Spearman on at least three nonconstant pairs | `github_enabled`, `github_deep_enabled` |
| PR size versus review latency | Same size; first submitted review hours; excludes unreviewed or missing observations | `github_enabled`, `github_deep_enabled` |
| Code age | Surviving first-parent introduced lines at cutoff in elapsed-day buckets | `rework_enabled` |
| Specialization | HHI over distinct ordinary commit-directory touches | Git history |
| Project overlap | Shared / union exact normalized Git identities; incomplete project histories yield null | Multiple configured tabs |
| Seasonality | Local weekday/hour distinct repository/SHA counts, including zero cells | Git history |

Use the date controls for historical metrics. Current ownership and LoC metrics ignore date and contributor
filters; GitHub metrics apply the bot filter to PR or issue authors, not Git identities. Git history scope and
exclusions bound all results. Review, ownership and provenance data can be partial or unavailable. Do not
interpret line attribution as expertise, static source composition as executed tests, or correlations as causal.
Backlog reconstruction cannot observe all reopen events and is not a probabilistic prediction.

## Dashboard scope

- Engineering Knowledge Risk: bus factor, fragmentation, attribution, specialization.
- Contributor Lifecycle: onboarding, retention, specialization, collaboration, seasonality.
- Pull Request Efficiency: lifecycle, submitted reviews, paired latency, reviewer concentration.
- Predictive Repository Analytics: backlog extrapolation, SPC, anomalies, survival.
- Maintainability and Technical Debt: Python AST quality, age, size, coupling, ownership proxies.
- Software Delivery Performance: published releases, PR lifecycle and retained workflow run evidence; not DORA deployment metrics.
- CI Performance and Reliability: retained latest workflow-attempt outcomes, queue and elapsed proxies; no job or step timings.
- Dependency Health: recognized manifest and lockfile paths in current readable scope, not a dependency graph,
  package freshness, vulnerability or license scan. Excluded lockfiles cannot be observed.
- Test Quality and Coverage: test/source file and LoC composition, Python static quality and CI outcomes;
  no executed test or assertion counts, flaky-test detection, or line/branch coverage without actual artifacts.

The last three data limitations are intentionally explicit, rather than displaying unsupported numeric metrics.
Existing collected data does not establish production deployment, dependency-security or test-coverage telemetry.

## Warm runs

The incremental issue/PR merge indexes stable IDs and repository-local numbers rather than scanning the entire
population for every changed record. No freshness policy changes. Optional bounded snapshot reuse avoids all
issue/PR population requests or workflow-run requests for each eligible repository during the TTL. It does not
skip authentication, deep PR enrichment/release requests, remote Git work or the rest of the pipeline.

```yaml
github_incremental_enabled: true
github_actions_incremental_enabled: true
github_snapshot_cache_minutes: 5
github_actions_cache_minutes: 5
```

Both new settings default to 0 (always refresh), accept integers 0–60, require the corresponding incremental
cache and verified authentication scope, and preserve the actual source observation timestamp. Full reconciliation
still takes precedence when expired. `make refresh` / `make analyze-fresh` bypass reuse. Within the opted-in TTL,
changes may be unseen for up to that age. The next run after expiration refreshes the source. No network or
wall-clock speedup is claimed for the user's repositories without measurement.

## Dashboard regression validation

`tests/test_dashboard_navigation.py` runs the real Streamlit application against deterministic local Git repositories and mocked GitHub issue, PR, review, release and workflow responses. The test traverses all 34 sections in populated and empty-file tabs, checks headings, research metric sections, Plotly payloads, tab changes and URL restoration. Separate tests cover date filters and a real section PNG archive. No external API credentials are needed.

To additionally render and verify every distinct displayed PNG from the populated CCDSIAA fixture, run:

```bash
CONTRIBUTION_ANALYTICS_EXHAUSTIVE_PNG=1 .venv/bin/python -m pytest -s -v -ra -W error tests/test_dashboard_navigation.py
```

This opt-in check uses the installed Chrome/Kaleido renderer at production resolution and may take substantially longer than the normal CI suite. It does not contact GitHub.
