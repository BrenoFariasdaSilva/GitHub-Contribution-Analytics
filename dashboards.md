# Dashboard Gallery

This gallery documents every dashboard section in the current application. The primary example is the real local **CCDSIAA** project tab, using its three configured repositories: `CooperaAgro-Back`, `CooperaAgro-Front`, and `GitHub-Activity-Reports-Generator`. Publication of the visible dashboard analytics was authorized by the repository owner; source repositories, raw datasets, settings, credentials, and caches remain private.

Captured **2026-11-29** from the local checkout at the current Git HEAD (`c5a13fa`) after the required `make` startup completed analysis and exports for all configured project tabs. These are documentation snapshots, not live analytics. The comparable captures use the visible CCDSIAA scope, human contributors only, and the displayed date range `2024-10-30`–`2026-11-29`; chart values are therefore time- and snapshot-specific. Dark theme is primary. Light alternatives are included for Overview, Contributions Calendar, and Contributors.

## Contents

- [Overview](#overview)
- [Contributors](#contributors)
- [Git and code](#git-and-code)
- [Collaboration and delivery](#collaboration-and-delivery)
- [Advanced research](#advanced-research)
- [Configuration and export](#configuration-and-export)

## Overview

### 01 — Overview

The landing dashboard summarizes commits, contributors, current source lines, churn, files, languages, and the observed history window, with core activity charts. This is the representative CCDSIAA view.

![CCDSIAA Overview dashboard in dark theme](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/01-overview-dark.png)

![CCDSIAA Overview dashboard in light theme](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/01-overview-light.png)

### 02 — Contributions Calendar

Project-derived contribution intensity across the configured history. The capture preserves month labels, discrete Less/More legend semantics, and the dashboard’s real date scope.

![CCDSIAA contributions calendar in dark theme](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/02-contributions-calendar-dark.png)

![CCDSIAA contributions calendar in light theme](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/02-contributions-calendar-light.png)

### 03 — Contributors

Compares contributor activity and includes the canonical contributor profile, with the four-axis activity overview for commits, code review, issues, and pull requests. The screenshot uses the application’s real default profile selection.

![CCDSIAA contributor comparison and activity profile in dark theme](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/03-contributors-dark.png)

![CCDSIAA contributor comparison and activity profile in light theme](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/03-contributors-light.png)

## Git and code

### 04 — Git Commits

Commit timing, cadence, and contributor summaries derived from Git history.

![CCDSIAA Git commits dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/04-git-commits-dark.png)

### 05 — Lines of Code

Current tracked source size alongside historical change volume. Lines are measured under the configured file scope and exclusions.

![CCDSIAA Lines of Code dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/05-lines-of-code-dark.png)

### 06 — Code Ownership

Surviving-line attribution and ownership concentration. Ownership is a current committed-line proxy, not a personnel or expertise judgment.

![CCDSIAA Code Ownership dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/06-code-ownership-dark.png)

### 07 — Pull Requests

GitHub pull-request activity for the CCDSIAA repositories. Availability and depth follow the configured GitHub authentication and collector settings.

![CCDSIAA Pull Requests dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/07-pull-requests-dark.png)

### 08 — Issues

GitHub issue activity and lifecycle summaries for the selected project scope.

![CCDSIAA Issues dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/08-issues-dark.png)

### 09 — Repository Comparison

Compares the three repositories within the CCDSIAA project tab; this is not a single-repository view.

![CCDSIAA repository comparison dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/09-repository-comparison-dark.png)

### 10 — Project Comparison

Cross-project comparison across the configured tabs, with CCDSIAA included as one project. It must not be read as exclusively CCDSIAA data.

![Cross-project comparison including CCDSIAA](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/10-project-comparison-dark.png)

### 11 — Languages

Language composition and source-size summaries for the selected repositories.

![CCDSIAA Languages dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/11-languages-dark.png)

### 12 — Files and Modules

File-level and module-level change summaries under the configured path classification.

![CCDSIAA Files and Modules dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/12-files-and-modules-dark.png)

## Collaboration and delivery

### 13 — Collaboration

Shared-file collaboration, contributor relationships, and coordination patterns.

![CCDSIAA Collaboration dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/13-collaboration-dark.png)

### 14 — Historical Trends

Longitudinal activity and code-evolution trends bounded by the configured history scope.

![CCDSIAA Historical Trends dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/14-historical-trends-dark.png)

### 15 — Data Explorer

Filterable commit data with CSV export controls. The screenshot shows the real explorer interface rather than a static table approximation.

![CCDSIAA Data Explorer dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/15-data-explorer-dark.png)

### 16 — Export Reports

Available report and chart export controls for the current project scope.

![CCDSIAA Export Reports dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/16-export-reports-dark.png)

### 17 — Configuration / Data Sources

Reports the configured repositories, source capabilities, and data-source coverage. It does not publish the private `settings.yaml` contents.

![CCDSIAA Configuration and Data Sources dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/17-configuration-data-sources-dark.png)

### 18 — Repository Activity

Repository-level activity summaries for the selected CCDSIAA repositories.

![CCDSIAA Repository Activity dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/18-repository-activity-dark.png)

### 19 — Contributor Insights

Contributor-focused activity and specialization signals. These are descriptive analytics, not performance evaluations.

![CCDSIAA Contributor Insights dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/19-contributor-insights-dark.png)

### 20 — Code Evolution

Code evolution and churn views across the configured history.

![CCDSIAA Code Evolution dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/20-code-evolution-dark.png)

### 21 — Churn & Rework

Change churn and rework hotspots. Rework availability follows the enabled collectors and compatible history.

![CCDSIAA Churn and Rework dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/21-churn-and-rework-dark.png)

### 22 — Commit Patterns

Temporal, size, and seasonality patterns in observed commits.

![CCDSIAA Commit Patterns dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/22-commit-patterns-dark.png)

## Advanced research

### 23 — Metric Definitions

The application’s measurement definitions, coverage notes, and interpretation boundaries.

![CCDSIAA Metric Definitions dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/23-metric-definitions-dark.png)

### 24 — CI / CD

GitHub Actions reliability and workflow-run summaries where retained Actions data is available. This is not a deployment-performance guarantee.

![CCDSIAA CI and CD dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/24-ci-cd-dark.png)

### 25 — Code Quality

Static Python quality proxies such as complexity, function size, and documentation coverage; this is not a runtime quality assessment.

![CCDSIAA Code Quality dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/25-code-quality-dark.png)

### 26 — Engineering Knowledge Risk

Ownership fragmentation, bus-factor proxies, and specialization signals. These do not establish individual expertise or personnel risk.

![CCDSIAA Engineering Knowledge Risk dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/26-engineering-knowledge-risk-dark.png)

### 27 — Contributor Lifecycle

First-observed onboarding, retention, and contribution lifecycle summaries. Retention is censored and bounded by the configured Git history.

![CCDSIAA Contributor Lifecycle dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/27-contributor-lifecycle-dark.png)

### 28 — Pull Request Efficiency

Merged-PR lifecycle, submitted-review timing, and paired size/latency analysis. Open or unmerged PRs are excluded from paired metrics, and missing observations are not zeros.

![CCDSIAA Pull Request Efficiency dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/28-pull-request-efficiency-dark.png)

### 29 — Predictive Repository Analytics

Backlog extrapolation, control signals, anomalies, and survival views. These are descriptive research signals, not calibrated probabilities or causal forecasts.

![CCDSIAA Predictive Repository Analytics dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/29-predictive-repository-analytics-dark.png)

### 30 — Maintainability and Technical Debt

Static quality, code age, change concentration, coupling, and ownership proxies. No monetary technical-debt estimate or universal maintainability score is inferred.

![CCDSIAA Maintainability and Technical Debt dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/30-maintainability-and-technical-debt-dark.png)

### 31 — Software Delivery Performance

Release, pull-request, review, and workflow-run proxies. This dashboard does not measure production deployments, change-failure rate, recovery time, or DORA lead time.

![CCDSIAA Software Delivery Performance dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/31-software-delivery-performance-dark.png)

### 32 — CI Performance and Reliability

Retained latest-attempt workflow timing and reliability. Queue time is limited to first attempts, elapsed time is a proxy, and flaky-test inference is not made.

![CCDSIAA CI Performance and Reliability dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/32-ci-performance-and-reliability-dark.png)

### 33 — Dependency Health

Dependency inventory evidence only. This is not vulnerability scanning and does not establish resolved version freshness, license health, or a complete package graph; excluded lockfiles are not observable.

![CCDSIAA Dependency Health dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/33-dependency-health-dark.png)

### 34 — Test Quality and Coverage

Static test/source composition and Python documentation proxies. Executed test counts, assertion quality, flaky tests, and line/branch coverage require actual test artifacts.

![CCDSIAA Test Quality and Coverage dashboard](https://raw.githubusercontent.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main/docs/assets/dashboards/34-test-quality-and-coverage-dark.png)

## Configuration and export

The gallery was captured through the running application’s normal controls. No synthetic data, alternate configuration, temporary settings file, private raw export, browser credential, source-code view, or absolute machine path is included. The screenshot inventory and final-image hashes are recorded in [`docs/dashboard-screenshots.json`](docs/dashboard-screenshots.json).
