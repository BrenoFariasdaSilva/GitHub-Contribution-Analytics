<div align="center">
  
# [GitHub-Contribution-Analytics.](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics) <img src="https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/blob/eb9af994aa7e9096bd8dad4bc15b91b01f38208c/.assets/Images/Github.svg"  width="3%" height="3%">

</div>

<div align="center">
  
---

GitHub Contribution Analytics is a local-first Streamlit dashboard for exploring contribution activity, source-code evolution, and Git history across configured repositories. User-supplied local repositories are read-only. URL-based repositories are cloned into a managed cache that the application refreshes; it never pushes or rewrites remote history.

Explore repository activity, contributor patterns, code churn and survival, file coupling, code ownership, pull requests, issues, GitHub Actions and Python code quality. Organize repositories into project tabs, compare their evolution and export the results as CSV, JSON, HTML, PNG or ZIP files.

[Dashboard Gallery](dashboards.md) — browse authentic screenshots of every dashboard section, captured from the running application.

[Live Demo](https://brenofariasdasilva.github.io/GitHub-Contribution-Analytics/)

---

</div>

<div align="center">

![GitHub Code Size in Bytes](https://img.shields.io/github/languages/code-size/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![GitHub Commits](https://img.shields.io/github/commit-activity/t/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main)
![Analysis](https://img.shields.io/badge/Analysis-Git%20History-30363d)
[![Tests and quality checks](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/actions/workflows/ci.yml)
[![Combined coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FBrenoFariasdaSilva%2FGitHub-Contribution-Analytics%2Fcoverage-badges%2Fcoverage.json)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/actions/workflows/ci.yml)
[![Statement coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FBrenoFariasdaSilva%2FGitHub-Contribution-Analytics%2Fcoverage-badges%2Fstatements.json)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/actions/workflows/ci.yml)
[![Branch coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FBrenoFariasdaSilva%2FGitHub-Contribution-Analytics%2Fcoverage-badges%2Fbranches.json)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/actions/workflows/ci.yml)
![GitHub Last Commit](https://img.shields.io/github/last-commit/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![GitHub Forks](https://img.shields.io/github/forks/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![GitHub Language Count](https://img.shields.io/github/languages/count/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![GitHub License](https://img.shields.io/github/license/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![GitHub Stars](https://img.shields.io/github/stars/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![GitHub Contributors](https://img.shields.io/github/contributors/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![wakatime](https://wakatime.com/badge/github/BrenoFariasdaSilva/GitHub-Contribution-Analytics.svg)
[![GitHub Created At](https://img.shields.io/github/created-at/BrenoFariasdaSilva/GitHub-Contribution-Analytics)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
[![Open Issues](https://img.shields.io/github/issues/BrenoFariasdaSilva/GitHub-Contribution-Analytics)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/issues)
[![Closed Issues](https://img.shields.io/github/issues-closed/BrenoFariasdaSilva/GitHub-Contribution-Analytics)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/issues?q=is%3Aissue+is%3Aclosed)
[![Open Pull Requests](https://img.shields.io/github/issues-pr/BrenoFariasdaSilva/GitHub-Contribution-Analytics)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/pulls)
[![Closed Pull Requests](https://img.shields.io/github/issues-pr-closed/BrenoFariasdaSilva/GitHub-Contribution-Analytics)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/pulls?q=is%3Apr+is%3Aclosed)
[![Monthly Commits](https://img.shields.io/github/commit-activity/m/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/commits)
[![Merged PRs](https://img.shields.io/github/issues-search/BrenoFariasdaSilva/GitHub-Contribution-Analytics?query=is%3Apr%20is%3Amerged&label=merged%20PRs&color=blue)](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/pulls?q=is%3Apr+is%3Amerged)
![Language](https://img.shields.io/badge/Language-Python-3776AB)
![UI](https://img.shields.io/badge/UI-Streamlit-ff4b4b)

![Repobeats Statistics](https://repobeats.axiom.co/api/embed/1baf2fdc789267d25b7a24b9755164ef7dc772e4.svg)

</div>

## Table of contents

- [Features](#features)
- [Requirements](#requirements)
- [Setup](#setup)
- [Configuration](#configuration)
- [Install and run](#install-and-run)
- [Commands](#commands)
- [Dashboard](#dashboard)
- [Metric definitions](#metric-definitions)
- [Exports](#exports)
- [Privacy and GitHub API](#privacy-and-github-api)
- [Limitations](#limitations)
- [Development verifications](#development-verifications)
- [Contributing](#contributing)
- [Collaborators](#collaborators)
- [License](#license)

## Requirements

### External dependencies

| Dependency | Required for | Setup behavior |
| --- | --- | --- |
| [Python](https://www.python.org/downloads/) 3.12+ with pip and venv | Application execution | OS launchers offer installation of a compatible interpreter |
| [Git](https://git-scm.com/) | Repository history and local analytics | Setup checks and offers installation |
| [GitHub CLI (`gh`)](https://cli.github.com/) | Optional GitHub issue, PR, review and Actions analytics | Setup checks and offers installation when GitHub analytics are enabled; authentication is explicit |
| Chrome or Chromium | Optional PNG chart rendering | Setup probes Kaleido and offers a compatible Chrome download if needed |
| [GNU Make](https://www.gnu.org/software/make/) | Optional Makefile commands | Install separately or use the portable bootstrap without Make |
| Web browser | Interactive dashboard | Use an existing browser |

At least one accessible Git repository (local path or remote URL) must be configured. Internet access is needed to install missing dependencies, refresh remote repositories or collect GitHub API data. Git-only analysis of local or already cached repositories can work offline.

### Python dependencies

The setup pipeline creates `.venv` and installs the packages in [requirements.txt](requirements.txt). The direct dependencies are:

| Package | Version | Purpose |
| --- | --- | --- |
| pandas | `>=2.2,<3` | Data processing and statistical aggregation |
| plotly | `>=6.1.1,<7` | Interactive charts |
| streamlit | `>=1.40,<2` | Dashboard |
| PyYAML | `>=6.0,<7` | Configuration |
| kaleido | `>=1,<2` | Static PNG rendering |
| `requests` | `>=2.27,<3` | Persistent authenticated GitHub HTTP sessions |
| pytest | `>=8.0,<9` | Automated tests |
| ruff | `>=0.8,<1` | Linting and formatting |
| coverage | `>=7.13,<8` | Statement and branch coverage |
| numpy | `>=1.26,<2.5` | pandas 2.x timedelta compatibility |

[pyproject.toml](pyproject.toml) declares the Python version and `setuptools>=68` for package builds. Transitive dependencies are installed by pip.

## Setup

### Obtain the application

```bash
git clone https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics.git
cd GitHub-Contribution-Analytics
```

If Git is not installed yet, download and extract the [repository archive](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/archive/refs/heads/main.zip) instead. The setup helper can then offer to install Git.

### Create the local settings file

For a fresh installation, copy [settings.example.yaml](settings.example.yaml) to `settings.yaml` in the application root. Do not replace an existing configuration. On macOS/Linux:

```bash
[ -e settings.yaml ] || cp settings.example.yaml settings.yaml
```

On Windows (PowerShell):

```powershell
if (-not (Test-Path settings.yaml)) { Copy-Item settings.example.yaml settings.yaml }
```

Alternatively, run `python3 scripts/project_setup.py config` (Windows: `py -3 scripts/project_setup.py config`) when Python is available. The helper also creates the file during installation. Existing installations automatically copy `config/settings.yaml` to the root if the root file is missing; the old file is left intact.

**Do not overwrite an existing `settings.yaml` when upgrading.** Merge any new keys from the example configuration into your local settings file. The actual settings file is ignored by Git and may contain private repository names and local filesystem paths.

## Configuration

### Repositories and project tabs

Edit `settings.yaml` with repository names and exactly one `path` or `url` per entry. Local and remote sources can be mixed:

```yaml
tabs:
  Project A:
    repositories:
      local-project:
        path: /home/user/projects/local-project
      backend:
        url: https://github.com/OWNER/backend.git
        github: OWNER/backend
  Project B:
    repositories:
      frontend:
        url: https://github.com/OWNER/frontend.git
      private-project:
        url: git@github.com:OWNER/private-project.git
```

Each named tab contains its own `repositories` mapping. Tabs appear above the dashboard in case-insensitive alphabetical order. Tabs with equal case-folded names retain their YAML order. Repository names must be unique across tabs. Existing top-level `repositories` settings remain supported as a single dashboard without a tab selector; do not mix both formats.

HTTPS URLs may omit `.git`; `ssh://` and `file://` URLs are also accepted. The optional `github: OWNER/REPOSITORY` mapping selects a GitHub.com repository for API metrics and is never used as a clone source. If omitted, the collector recognizes GitHub.com URLs or the local `origin` remote automatically. Specify the actual owner and repository for forks or SSH host aliases.

URL sources need no manual clone. The application creates full-history working clones under `data/repositories/` using a safe name and source hash. It reuses them on later runs, fetches remote branches and checks out the remote's current default branch in the **managed** working tree before measuring current LoC. Local path sources are read-only. Failed refreshes after a successful clone use the last cached revision with a **stale cached data** warning; uncached remote sources cannot be analyzed offline. Damaged or mismatched caches are reported and left untouched for manual removal.

### Global settings and identities

Global settings apply to every tab. The following are the defaults in the example configuration:

```yaml
display_name: ""
timezone: America/Sao_Paulo
exclude_dirs: [node_modules, .git, dist, build, coverage, .next, .venv, venv, vendor, generated]
exclude_files: [yarn.lock, package-lock.json, pnpm-lock.yaml]
bot_patterns: ['[bot]', 'bot@', 'dependabot']
aliases: {}
```

- `CONTRIBUTION_ANALYTICS_CONFIG` selects an alternate settings file; the CLI also supports `--config PATH`.
- Display-name precedence is runtime `--display-name`, nonempty `CONTRIBUTION_ANALYTICS_DISPLAY_NAME`, nonempty YAML `display_name`, Git origin, then the application directory.
- Calendar metrics use the validated `timezone`. `aliases` canonicalizes contributors using exact email/name matches only; similarity-based identity merging is not performed.
- Exclusions and bot patterns define which files and identities are eligible for the relevant analyses.

### Git history scope

```yaml
history_scope: all_refs
```

| Value | History population |
| --- | --- |
| `all_refs` | Commits reachable from all available refs; legacy default |
| `default_branch` | History reachable from the resolved default ref |
| `head` | History reachable from current HEAD |
| `first_parent` | First-parent history of the resolved default ref |

Ordinary numstat excludes merges in every mode. Delivered-tree line provenance is a separate default-ref first-parent model, including merge integration changes. Changing `history_scope` requires reanalysis of every repository.

### File classification and exclusions

```yaml
file_scope: all
generated_patterns: []
```

| Value | Included files |
| --- | --- |
| `all` | Legacy inclusion after configured exclusions |
| `source` | Paths classified as source code |
| `source_and_tests` | Paths classified as source or test code |

Classification is heuristic and path-based. Categories include source, test, generated, documentation, configuration and other. Generated-path rules take precedence. Extend `generated_patterns` with case-insensitive filename/path globs; built-in patterns recognize common generated, minified, vendored and lockfile paths. The selected file scope is applied to numstat, current LoC and line provenance. Renames crossing an exclusion boundary are omitted from ordinary churn. Reanalyze after changing classification or exclusions.

### Optional analytics

Merge the desired top-level settings into your actual `settings.yaml`. These are the example defaults:

```yaml
github_enabled: true
github_deep_enabled: false
rework_enabled: false
ownership_enabled: false
github_actions_enabled: false
code_quality_enabled: false
```

| Setting | Enables | Additional prerequisites |
| --- | --- | --- |
| `github_enabled` | Issues and pull requests, event and lifecycle statistics | Authenticated `gh`, repository access |
| `github_deep_enabled` | PR details and reviews, review networks, bug-labelled issues and releases | `github_enabled: true` |
| `rework_enabled` | Recent rework, historical LoC, survival, half-life, Kaplan–Meier and rework hotspots | Supported complete default-ref history |
| `ownership_enabled` | Committed surviving-line attribution and concentration | Git history and blame support |
| `github_actions_enabled` | Retained workflow-run reliability and timing metrics | `github_enabled: true`, Actions read access |
| `code_quality_enabled` | Python AST complexity, function length and docstring coverage | Supported committed Python files |

PR size versus line rework requires **all three** of `github_enabled`, `github_deep_enabled` and `rework_enabled`. The other local research metrics, such as change-size distributions and temporal coupling, do not require separate collector flags.

The dashboard displays copyable YAML instructions in the affected metric section when prerequisites are disabled. **Configuration / Data Sources** lists configured capabilities, while **Metric Definitions** provides their measurement scopes and coverage. Enabled does not mean collected successfully.

After changing collector flags, scopes or exclusions, run `make analyze` and reload the dashboard. Use `make export` to refresh report files. Without Make, run the portable bootstrap or the direct analysis command described below. Initial line provenance, blame analysis and deep GitHub collection can be expensive.

### Performance and cache settings

```yaml
github_workers: 1                   # 1–4 per-repository PR fallback workers
github_pr_cache_hours: 0            # 0 = strict fresh PR observations, otherwise 1–720
repository_workers: 1              # 1–8 independent repositories
github_global_max_concurrency: 4    # shared limit of 1–4 API operations
github_transport: cli              # cli, http, or auto
github_graphql_batch_size: 0        # 0 = REST only; 1–25 PRs per GraphQL query
github_conditional_requests: false
github_incremental_enabled: false
github_actions_incremental_enabled: false
github_full_reconcile_hours: 168    # 1–720 hours between complete population checks
startup_mode: refresh_first        # or stale_while_revalidate
incremental_exports: false
png_on_demand: false
performance_history_enabled: false
```

The example defaults retain synchronous startup and complete GitHub population collection. For a large
workspace, opt into the incremental flags, persistent HTTP (`auto`), a GraphQL batch size of 25, a
small repository worker count (e.g. 4), and bounded PR reuse (e.g. 168 hours). The global request
scheduler limits combined worker concurrency; permission failures are not retried as rate limits.
The HTTP client resolves authentication through gh once, retains the credential in memory, and
reuses per-worker connections. If the token cannot be resolved, the CLI is the fallback. GraphQL
uses the same PR metrics as REST, and incomplete review connections or mismatched PR revisions
are fetched through complete REST pagination. Conditional requests validate each REST page independently.

Incremental issue/PR updates use overlapping synchronization boundaries and stable record identities;
PR pages are traversed in updated-descending order using HTTP. Actions refreshes runs created within
at least the past 31 days and older unfinished runs; saturated filtered windows are split, with full
collection as fallback. Deleted, transferred, retention-expired or older changed observations may
remain until full reconciliation. The age of the last full population check is exposed in coverage.
This is bounded freshness, not exact real-time equivalence. PR details and reviews are reused only
for complete, unexpired observations with a matching fresh PR revision and authenticated scope.
Review edits or access changes may not update a PR timestamp. Run `make refresh` for fresh full
collection, unconditional REST requests and report rebuilding. Failed observations are not silently
reported as zero or published as successful fresh data.

#### Local cache layout

| Location | Contents |
| --- | --- |
| `data/cache/analytics.sqlite3` | Versioned PR, issue, Actions and conditional REST response records |
| `data/cache/github-pr/` | Legacy compatible PR JSON entries, migrated lazily to SQLite |
| `data/cache/history/` | Incremental ordinary Git numstat records |
| `data/cache/quality/` | Python AST results by committed blob |
| `data/rework/` | First-parent line provenance |
| `data/ownership/` | Committed Git blame attribution |
| `data/cache/exports/` | Report content and input manifests |
| `data/cache/setup/` | Successful environment and browser verification stamps (up to 24 hours) |
| `data/cache/performance.sqlite3` | Opt-in local timing and API operation history |
| `data/processed/snapshots/` | Immutable processed generations selected by `data/processed/CURRENT` |
| `data/repositories/` | Managed remote Git clones |

All are ignored by Git. Existing legacy processed files are readable until a new generation is
published. Retired generations remain on disk to avoid deleting an active reader's snapshot;
with all dashboard/collector processes stopped, retain the generation named by `CURRENT` and
remove older generations manually if needed. Do not delete the active generation or blindly clear
`data/`; full refresh does not require deleting caches. Local Git caches continue to check reachable
history, configuration and repository policy; working-tree LoC is measured afresh on every analysis.

## Install and run

Choose one of the following methods after configuring at least one repository. The pipeline reuses a compatible `.venv` and satisfied Python dependencies (installing only when needed), checks Git and enabled GitHub CLI requirements, probes the PNG renderer, analyzes configured repositories, generates reports and starts Streamlit.

### Using Make

With Python 3.12+ and GNU Make installed:

```bash
make
```

`make` is equivalent to `make run`. It refreshes repositories and mutable GitHub observations, reuses eligible collector caches, generates reports and starts Streamlit. With `startup_mode: stale_while_revalidate`, a compatible previously published generation is served immediately while a supervised local worker performs analysis and exports. The first run, changed source policy or unverifiable/changed GitHub authentication uses synchronous startup. The dashboard shows refresh status and reloads after atomic analysis publication; reports may finish afterward. Closing the server stops its owned worker. For a quick reopening without any refresh, use `make serve`; for reports from existing processed data, use `make export-cached`. Use `make refresh` to bypass persistent collector caches and launch with newly calculated reports. Use `make refresh-fast` for an uncached run with GraphQL batching enabled by `github_graphql_batch_size`;
`make refresh` remains the uncached REST reference. Both recompute all enabled metrics, regenerate reports,
and populate the configured caches. For analysis only, use `make analyze-fresh-fast`. The first run after an
upgrade or cache invalidation may remain expensive.

Startup output reports dependency checks, per-repository collector durations, cache hits/misses, per-tab export durations and total time through Streamlit's server-ready announcement. With `performance_history_enabled: true`, these stage timings and API operation counters are retained locally; view them with `make performance` or Configuration / Data Sources. CLI pagination counts as one scheduler operation rather than an exact count of HTTP requests. The first successful dashboard script completion is reported separately; this is not a measurement of browser painting. Timing begins in the bootstrap process, excluding negligible Make/process startup overhead.

On Windows, GNU Make must be installed separately. The Makefile selects `.venv/Scripts/python.exe` on Windows and `.venv/bin/python` on macOS/Linux. It uses the Windows Python launcher (`py -3`) or `python3` elsewhere; override `PYTHON` if needed.

### Portable setup without Make

With Python 3.12+ already installed:

```bash
python3 scripts/bootstrap.py run
```

On Windows:

```powershell
py -3 scripts/bootstrap.py run
```

Use `install` instead of `run` to prepare dependencies without launching analysis and the dashboard. Use `serve` for cache-only startup or `run --fresh` for a full collector refresh.

If Python is missing or incompatible, the OS launchers can offer installation first. On supported POSIX systems:

```bash
sh scripts/bootstrap.sh
```

On Windows:

```powershell
powershell -File scripts/bootstrap.ps1
```

The launchers verify that Python 3.12+ is usable before invoking the portable pipeline. GNU Make is not required. The Windows launcher does not change execution policy; if blocked, use an approved local execution method or the direct Python command.

### Automatic dependency installation

The installers print proposed commands and request approval before installing. Package availability, network access, supported architectures and permissions vary by platform. Unsupported systems receive manual installation instructions rather than a guarantee of automatic installation.

| Platform | Python launcher | Git installer | GitHub CLI installer |
| --- | --- | --- | --- |
| macOS | Homebrew | Homebrew or Apple Command Line Tools | Homebrew or MacPorts |
| Windows | WinGet | WinGet, Chocolatey or Scoop | WinGet, Chocolatey or Scoop |
| Linux | APT, DNF, Pacman, Zypper or APK | APT, DNF, Yum, Pacman or Zypper | APT, DNF, Yum, Pacman, Zypper or APK |
| FreeBSD | PKG | Manual installation | PKG |
| Other platforms | Compatible Python installed manually | Manual installation | Manual installation where needed |

Linux package installation may require `sudo`; Chocolatey may require an administrator terminal. Some distributions do not provide Python 3.12+ in their default repositories. If installation does not provide a usable interpreter or executable, install it manually or restart the terminal after PATH changes.

If system installation of `gh` is unavailable or fails, setup can offer an official GitHub CLI release download for supported Linux, macOS and Windows architectures. It verifies the published SHA-256 checksum, tests the executable and installs it under ignored `.tools/github-cli/` without administrator privileges. The helper and application recognize this managed CLI even when `gh` is not on the shell PATH. See the [official GitHub CLI installation instructions](https://github.com/cli/cli/blob/trunk/docs/install_linux.md).

| Environment variable | Behavior |
| --- | --- |
| `PYTHON_INSTALL_APPROVED=1` | Pre-approve the displayed Python installer command |
| `AUTO_INSTALL_GIT=0` | Disable automatic Git installation |
| `GIT_INSTALL_APPROVED=1` | Pre-approve the displayed Git installer command |
| `AUTO_INSTALL_GH=0` | Disable automatic GitHub CLI installation |
| `GH_INSTALL_APPROVED=1` | Pre-approve the displayed GitHub CLI installation method |
| `AUTO_INSTALL_CHROME=0` | Disable the optional Chrome download |
| `CHROME_INSTALL_APPROVED=1` | Pre-approve Chrome for Testing download through Kaleido |
| `BROWSER_PATH` | Use a supported manually installed browser for PNG rendering |

PNG export uses Plotly with Kaleido 1.x and requires Chrome or Chromium. Setup probes actual PNG rendering; a missing browser does not block Git analytics. A declined or failed `gh` installation likewise allows Git-only analysis to continue, with coverage reasons. Git itself is required. Authentication is never started automatically.

### Authenticate GitHub CLI

Skip this step for Git-only analysis with `github_enabled: false`. Otherwise, after installing the dependencies, authenticate once:

```bash
make gh-login
```

Without Make, run `python3 scripts/project_setup.py gh-login` (Windows: `py -3 scripts/project_setup.py gh-login`). If the system `gh` executable is on PATH, `gh auth status --hostname github.com` and `gh auth login --hostname github.com` also work.

The account must have read access to the configured repositories. See [Privacy and GitHub API](#privacy-and-github-api) for token permissions and private-repository handling. After authentication, run `make` or the portable bootstrap to refresh the data.

### Manual execution

For direct control over each step on macOS/Linux:

```bash
python3 scripts/project_setup.py ensure-git
python3 scripts/project_setup.py config
python3 -m venv .venv
.venv/bin/python -m pip install --no-user -r requirements.txt
.venv/bin/python scripts/project_setup.py ensure-configured-gh
.venv/bin/python scripts/bootstrap.py ensure-chrome
# If GitHub analytics are enabled and authentication is needed:
# .venv/bin/python scripts/project_setup.py gh-login
.venv/bin/python main.py diagnostics
.venv/bin/python main.py analyze --repo all
.venv/bin/python main.py export --all
.venv/bin/python -m streamlit run app.py
```

On Windows, use `py -3` for the initial setup commands and `.venv\Scripts\python.exe` for the remaining commands. When a managed GitHub CLI is needed, the application recognizes it independently of PATH.

## Commands

Run Make commands from the application root:

| Command | Purpose |
| --- | --- |
| `make` / `make run` | Install, analyze, export and launch the dashboard |
| `make install` | Prepare the environment and check dependencies |
| `make analyze` | Refresh all configured repositories, reusing eligible collector caches |
| `make analyze-fresh` | Analyze all repositories without reusing collector caches |
| `make refresh` | Uncached REST collector refresh, reports and dashboard launch |
| `make refresh-fast` | Uncached optimized collector refresh using GraphQL when configured; reports and dashboard |
| `make analyze-fresh-fast` | Uncached optimized collector refresh without reports or dashboard |
| `make serve` | Launch with existing processed data; no installation, collection or export |
| `make export-cached` | Generate reports from existing processed data without collection |
| `make export` | Refresh analysis and generate reports |
| `make diagnostics` | Check configuration and repository/cache states |
| `make performance` | Show recent private local execution timings and API operation counters |
| `make check-git` | Check Git without installing it |
| `make ensure-git` / `make install-git` | Check and offer to install Git |
| `make check-gh` | Check GitHub CLI |
| `make ensure-gh` / `make install-gh` | Check and offer to install GitHub CLI |
| `make gh-login` | Start explicit GitHub authentication |
| `make check-chrome` | Check the PNG renderer (after installing Python dependencies) |
| `make ensure-chrome` | Check and offer browser installation (after installing Python dependencies) |
| `make test` | Run the test suite |
| `make lint` | Run Ruff |
| `make clean` | Remove `.pytest_cache` and `.ruff_cache` |

Activate the virtual environment or use its Python interpreter for direct CLI commands:

| Command | Purpose |
| --- | --- |
| `python main.py [--config PATH] analyze --repo all` | Analyze every configured repository |
| `python main.py analyze --repo all --fresh` | Bypass persistent collector caches |
| `python main.py analyze --repo CONFIGURED_NAME` | Analyze one repository; retain unselected cached analytics |
| `python main.py export --all` | Generate CSV, JSON and HTML reports from processed data |
| `python main.py diagnostics` | Inspect local repository and managed cache states without network access |
| `python main.py diagnostics --refresh` | Clone or fetch remote sources and report refresh, offline or authentication status |
| `python main.py test` | Run the test suite |
| `python -m streamlit run app.py` | Start the dashboard from processed data |

After a cache schema or measurement-scope change, refresh all repositories before comparing results.

## Dashboard

### Navigation and filters

The dashboard organizes analytics by page and project tab. Switch tabs using the selector above the dashboard: the active tab is stored in the browser URL, the selected page stays the same, and repository/contributor/date/bot filters reset to the new tab defaults. Repository colors are stable and derived from each configured name. Each of the 34 sections has a single heading; configuration and performance history appear only in Configuration / Data Sources. The activity calendar uses one cell per calendar day, including year boundaries, and hourly charts use exact weekday/hour cells. Dates outside the selected calendar scope are blank, not zero.

Standard charts, explorers and dashboard exports are scoped to the active tab. Individual measurement families may use a different filter population (for example, first-parent provenance ignores author/bot filters, and committed ownership is a snapshot). Those scopes are displayed alongside the metrics. The explicit **Project Comparison** page compares selected tabs with a separate common date range and bot policy, independent of sidebar repository/contributor selections.

| Page or group | Available analytics |
| --- | --- |
| Overview, Repository Activity, Contributor Insights, Contributors | Commit counts, contributors, activity trends and repository distributions |
| Git Commits, Commit Patterns, Contributions Calendar | GitHub-style daily calendar, authored commit history, timing, streaks, Conventional Commits and change-size distributions |
| Code Evolution, Lines of Code, Historical Trends | Current physical LoC, historical activity, additions, deletions and churn |
| Churn & Rework | Normalization, concentration, rework, historical size, survival, anomalies, hotspots and PR correlations |
| Repository Comparison, Project Comparison | Within-tab repository metrics and explicit cross-tab comparisons |
| Languages, Files and Modules | Language distributions, file categories, file/module activity and temporal coupling |
| Collaboration, Code Ownership | Shared-file networks, optional review networks and committed blame attribution |
| Issues, Pull Requests | GitHub event counts, snapshots, lifecycle and review metrics |
| CI / CD | Retained GitHub Actions workflow-run metrics |
| Code Quality | Python AST-based static metrics |
| Data Explorer, Export Reports | Filtered data and generated reports |
| Metric Definitions, Configuration / Data Sources | Formulas, scopes, collector prerequisites, source states and coverage |

### Contributor activity profiles

The **Contributions Calendar** uses a compact, Monday-first grid with one square per local authored date,
month labels above the grid, and five theme-aware GitHub-style color levels. Zero commits are shown in the
neutral color; dates outside the selected date range/year are blank. Color intensity is relative to the
maximum observed daily count, with a minimum scale ceiling of four commits; hover over a cell for the exact date and commit count.

In **Contributors**, select an individual Git contributor, confirm their linked GitHub account(s), and choose
an activity year within the sidebar date range. The profile displays their authored-commit calendar, counts,
coverage, and a four-direction activity overview (commits left, reviews up, issues right, PRs down).
The existing comparison and ranking charts remain available below the profile. The profile charts support
individual PNGs and the current-section PNG ZIP; the activity table supports CSV export.

Identity links are suggested only from GitHub noreply email addresses, or can be explicitly configured in
`settings.yaml` using the canonical Git contributor name:

```yaml
github_contributor_logins:
  Ada Lovelace: [ada-lovelace]
```

The setting is optional and does not invalidate the collection cache. You can also choose accounts manually,
including the GitHub-only option for a reviewer or issue author without a linked local Git identity.
Confirm suggested accounts: Git author names and emails are not independent authentication.

The four-axis percentages describe **observed activity in the selected repositories and dates**, not GitHub's
profile contribution rules. Commits count distinct SHAs; issues and PRs count creations. Code review counts
**distinct merged PRs reviewed before merge**, dated by merge, excluding self-review (including across linked
accounts). The existing cache does not store individual review submission dates or review populations for
open/unmerged PRs. Incomplete collection shows partial counts (`≥`, `*`); missing or unlinked categories show
`N/A`, not zero. Zero total activity has no defined percentage. No new API collection or dependencies are
required for these profiles.

### GitHub pages

**Issues** and **Pull Requests** display dated opening, latest closure and PR merge events, activity by day, repository and GitHub author, current-state totals, per-repository coverage and filtered CSV/PNG downloads. The event charts respect the active tab, selected repositories, local timezone, date range and bot filter. Select GitHub authors separately: Git commit identities cannot reliably be mapped to GitHub logins. Current-state totals include all creation dates for the selected authors/repositories and are labeled separately. Research lifecycle tables use their own documented event/snapshot scope; Git author filters are not GitHub identity filters.

With `png_on_demand: true`, individual charts keep their high-resolution PNG export behind a Prepare PNG button. The current-section ZIP uses exactly the displayed charts and is invalidated when the section, tab, filters, chart controls, or styled figures change. Filtered research tables and comparisons reuse bounded in-memory results keyed by the processed generation, configuration and filters.

### Metric availability

Disabled optional collectors display the exact required YAML settings in the relevant section. If a collector is configured but data is missing, use the displayed repository coverage and reasons to resolve the issue and refresh analysis. Missing, partial, stale or undefined data must not be interpreted as zero observations or a quality score. Empty charts show an explicit no-observations message rather than an empty plot or an invalid PNG download. Current tracked-file metrics remain available when the historical date filters match no commits.

## Metric definitions

Open **Metric Definitions** in the application for the metric-family catalog, history coverage and collector settings. Research tables share a calculation registry between the dashboard and CSV/JSON exports. Definitions, observation populations and prerequisites are explicit.

### Git activity, code size and identities

| Metric | Definition |
| --- | --- |
| Unique commits | SHA-deduplicated commits reachable from the selected history scope |
| Historical additions/deletions | Git `--numstat` line changes for ordinary (non-merge) commits after configured exclusions |
| Churn | Additions + deletions; not net growth |
| Net growth | Additions − deletions |
| Current LoC | Physical lines in Git-tracked, readable files after configured exclusions and classification; includes blank/comment lines and may reflect uncommitted tracked changes |
| Activity calendar | Authored Git commits in the configured timezone; not GitHub's official contribution calendar |
| Identity | Separate Git author and committer; canonicalization only through exact configured aliases |
| Commit timing | Local author timestamp distributions and intervals, not time spent programming |
| Repository comparison | Filtered commits, contributors, active days, LoC, churn and Conventional Commit adoption; not quality rankings |

Ordinary churn uses repository/commit observations, so shared SHAs may contribute to each repository even when unique commit totals are deduplicated.

### Normalized churn and repository concentration

**Churn & Rework** reports additions, deletions, net growth and ordinary-commit churn, normalized per repository/commit observation, calendar day, active day, contributor and 1,000 current physical lines. Relative churn divides by reference LoC; deletion ratio divides deletions by total churn. Undefined denominators are unavailable, not zero. Historical churn divided by current tracked LoC is a proxy, not historical codebase size.

Repository concentration reports each repository's churn share, cumulative Pareto share, largest share and HHI (sum of squared shares on a 0–1 scale). Zero total churn makes concentration undefined.

**Project Comparison** uses common dates and bot policy across chosen tabs, shows coverage for missing or old-schema data, and includes 21-day line-weighted survival/rework and date-filtered GitHub lifecycle events when all repositories have coverage for that source.

### Change-size distributions and churn classification

The change-size distribution reports mean, median, P75, P90, P95 and interquartile range of ordinary commit churn, the count and proportion of changes with at least 500 changed lines, median files/modules changed and median change entropy. Entropy is calculated from the distribution of positive changed-line counts across files and is measured in bits.

Churn by Conventional Commit type groups additions, deletions, ordinary commit observations and churn share, including nonconventional messages. Message labels are author-supplied, not verified intent.

### File and module hotspots and temporal coupling

File/module hotspots report ordinary nonbinary changed-line totals, unique commits, contributors, additions, deletions and net growth, grouped by repository plus path or directory. Historical names are preserved; renames are not retroactively collapsed.

Temporal file and directory coupling measures co-change frequency, Jaccard similarity and conditional probabilities from repository-local ordinary commit sets. A pair needs at least two co-changes. Commits touching over 100 entities at the selected level are excluded from both numerator and denominator; cross-repository coupling is not inferred.

### Weekly churn anomalies

Weekly churn anomalies use a trailing eight-complete-week median and median absolute deviation (MAD), with a robust z-score threshold of 3.5. Only prior complete weeks form the baseline. A zero MAD makes the score undefined; warm-up and undefined-baseline observations are not classified as normal or anomalous.

### Line rework and historical LoC

Requires `rework_enabled: true`.

The separate provenance model replays default-ref first-parent tree transitions, including merge integration changes, using committer timestamps. It tracks exact UTF-8 non-NUL regular-file lines via sequence matching and Git rename detection. Moves within a file can be classified as removal/addition. Binary, non-UTF-8 and nonregular files are outside scope; crossing an exclusion boundary changes the measured population.

Recent rework equals the number of removed lines introduced within the selected number of elapsed 24-hour days divided by all removed lines in the period. It is a proxy for recent rewriting, not evidence of wasted effort. Rework hotspots group removed-line events by repository and historical path/directory.

Historical LoC records physical UTF-8 text lines at first-parent snapshots. Historical relative churn divides first-parent additions plus removals by pre-period LoC (undefined for an empty baseline). Ordinary commit churn is never mixed with this denominator.

Contributor/bot filters do not apply to delivered-history provenance. Shallow or nonmonotonic histories are unavailable. Incremental caches store line-origin IDs, not source contents; history rewrites or relevant configuration changes rebuild the cache. Initial analysis can be large and expensive.

### Code survival and half-life

Requires `rework_enabled: true` and uses the same provenance model.

- **Mature-cohort survival:** Introduced lines surviving at 7, 14, 21, 30, 60 or 90 days divided by introductions with complete follow-up. Cohort rework is its complement. The selected analysis end and collection snapshot cap follow-up; horizon-specific denominators are shown.
- **Half-life:** Uses a fixed population with 90-day follow-up. Reports the first elapsed time at which at least half the lines have been removed; otherwise the threshold is not reached or the metric is unavailable.
- **Kaplan–Meier survival:** Weights observations by line count, incorporates removals and right-censors survivors at the earlier of the selected end or collection timestamp. The estimator multiplies `(1 − removals / at-risk lines)` over event times. No independence-based confidence interval is reported because lines within commits/files are dependent. Mature-cohort estimates remain available as a separate measurement.

### Collaboration and code ownership

Shared-file contributor edges are weighted by distinct paths changed by both contributors. Directed review edges count distinct merged PRs per reviewer/author pair and require `github_enabled: true` plus `github_deep_enabled: true`.

Code ownership requires `ownership_enabled: true`. It attributes surviving committed default-ref lines using Git blame, with repository/contributor shares, HHI, cumulative concentration, the number of contributors accounting for 50% of attributed lines, and primary contributor and contributor count per file. Results are cached by head and settings; untouched file attribution may also be reused on a proven safe linear extension. Merges, policy changes and other unsafe extensions require recomputation. It is a committed snapshot, independent of date, contributor and bot filters. Neither line attribution nor collaboration networks establish actual architectural ownership, individual knowledge, effort or team performance.

### Issue and pull request lifecycle

Requires `github_enabled: true`.

Issue metrics include observed opening and latest closure counts, resolution duration quantiles and open age at snapshot time. Net latest-event counts are not a reconstructed historical backlog; reopen timelines are absent.

PR metrics include merge-cycle duration quantiles, merged/resolved share and current open age. With `github_deep_enabled: true`, merged PR review observations also provide size, first submitted review and approval duration quantiles, review span, changes-requested events and unreviewed-merge proportions for observed reviews. Submitted approvals do not establish branch-protection satisfaction; change-request counts are not revision rounds.

### GitHub correlations, bug issues and releases

Requires `github_enabled: true` and `github_deep_enabled: true`. Line-rework correlations also require `rework_enabled: true`.

Merged PRs are joined to mature first-parent line cohorts by exact merge SHA only. Rebases, missing commits, zero introductions and incomplete follow-up can be unmatched. The dashboard reports matched sample size and Spearman rank correlation between PR size and rework; it does not establish causality. Explicit Git-generated revert references are a lower-bound proxy, not all reverts.

Bug issues are GitHub issues currently labelled `bug` and opened in the selected interval (not historical label events). Published release windows count ordinary `fix`-labelled commits in the following 30 days only when the full window is selected. Windows can overlap, and commit labels are not verified bugs. Enrichment requests are read-only but can be numerous; coverage is reported separately.

### GitHub Actions analytics

Requires `github_enabled: true` and `github_actions_enabled: true`.

The collector reads retained workflow-run records and latest attempt metadata. Measurements include completed-run counts, success and combined failure/timeout proportions, rerun frequency, first-attempt queue duration and latest-attempt elapsed time. Outcome rates use only completed runs with success, failure or timed-out conclusions; `updated_at` is an elapsed-time proxy. No job logs are collected, and the metrics do not claim production deployments or confirmed flaky tests.

### Python static code quality

Requires `code_quality_enabled: true`.

The standard-library AST collector measures function decision complexity, physical length and docstring presence in committed default-ref Python files. It reports complexity distributions and analysis coverage. Unsupported languages and parse failures are reported, not treated as zero. No analyzed code is executed. Successful AST measurements are cached by committed blob identity and interpreter version. Decision complexity is an explicit AST-based approximation, not cognitive complexity or a maintainability score.

## Exports

With `incremental_exports: true`, a complete unchanged report group is reused only when its exact inputs, analytics code version and file digests match. Changed groups are recalculated and only changed artifact bytes are replaced. Fresh observation timestamps can require recalculation even if source commits did not change. Files are published atomically individually; export status indicates when the full set is being regenerated.

The dashboard provides filtered CSV downloads and high-resolution PNG options for charts. **Prepare core Git PNG assets (ZIP)** packages the original cross-section local Git chart collection. **Prepare current section PNG assets (ZIP)** packages every displayed chart of the active section, including GitHub and research dashboards, with the current filters and chart controls. Individual chart downloads remain available. Charts and PNGs use the active light or dark theme with the same explicit colors, stable repository colors and chart-specific scales. PNG failures are reported rather than generating invalid downloads.

CLI CSV, JSON and HTML reports are generated under `exports/` for legacy configuration, or `exports/tabs/<tab-slug>-<hash>/` for separate project tabs. Advanced tables are generated alongside standard reports with scope and coverage information. Cross-tab reports are explicitly written to `exports/comparison/` rather than inside an individual tab. CLI comparisons use a common range from the earliest observed history through today, with bots included; dashboard downloads reflect their respective page filters.

GitHub exports include `github_issues`, `github_pull_requests` and their `_events` and `_coverage` variants. HTML and `analysis_metadata.json` include snapshot totals and explicit coverage. Optional provenance and deep GitHub caches are omitted from public metadata. Refresh exports after changing settings, and review private-repository aggregate reports before sharing.

## Privacy and GitHub API

Local repositories are read-only. Managed URL clones may be fetched and checked out, but no source remote is pushed or modified. Private Git sources use existing SSH keys, SSH agent or Git credential helper. Credentials in configured HTTPS URLs are rejected, and Git failure output does not echo URLs or credentials. Existing Git authentication and TLS/SSH verification remain in force.

Generated data remains local to the application; local settings, caches and generated CSV/JSON/HTML/PNG files are ignored by Git. Public JSON metadata excludes absolute local repository paths, and report text is HTML-escaped. Review generated files before sharing: author identities, repository names and GitHub metadata may be private.

### Authentication and access

Git history from public repositories requires no GitHub login. GitHub API analytics for public or private repositories use authenticated `gh` or the persistent HTTP transport authenticated through `gh`. Existing `GH_TOKEN` / `GITHUB_TOKEN` environment authentication is supported by `gh`; never put credentials in `settings.yaml`. Fine-grained tokens need appropriate repository read permissions (Issues, Pull requests and Actions as applicable); organization SSO authorization may be necessary. GitHub.com is supported; other hosts are not inferred. No API writes, PR creation or issue updates occur. `github_enabled: false` skips GitHub CLI setup/API calls and hides cached GitHub data, preserving Git-only analytics.

### Collection and coverage

The issue and PR collector uses `gh api --paginate` with `state=all` and `per_page=100`, not default limited search results. It excludes PR entries returned by the issues endpoint, deduplicates by repository-local number and separates merged PRs from PRs closed without merging. Endpoints are collected independently. A successful empty result is zero; failed requests, rate limits, missing authentication and inaccessible or disabled endpoints are reported as unavailable.

Base snapshot caches retain minimal fields (number, author login, bot flag, state, timestamps and collection timestamps; no title/body/comments or credentials). Optional collectors retain additional metric-specific metadata such as review events. When the opt-in PR enrichment cache is enabled, successful unchanged observations retain their original collection timestamps; cache-hit counts and observation ages are reported. A failed refresh does not retain stale counts for that endpoint; partial analysis of a single repository preserves unselected repositories' snapshots and timestamps.

GitHub event dates use the configured timezone. Closures and merges are grouped by the original author's login, not the actor who closed or merged the item. Counts are per configured repository, so configuring the same GitHub remote twice counts it twice.

## Limitations

- Ordinary history is collected in bulk with `git log`, using persistent numstat reuse where safe, and processed data is saved in `data/processed`. Managed clones use full history; shallow local repositories and stale remote snapshots are flagged. Rename detection depends on Git's output. Current LoC skips binary, unreadable and symlinked tracked files.
- The different Git-history populations are not interchangeable: ordinary commit activity, delivered first-parent provenance and committed default-ref snapshots use distinct scopes and timestamps. Path classification is heuristic, and surviving-line attribution is not semantic analysis.
- GitHub issue/PR lifecycle data is snapshot-based, not a complete historical timeline. Repeated reopen/close cycles, historical state and closing/merging actors are not collected. Review events are not revision rounds. Actions observations are limited to retained workflow-run records.
- Static code quality currently supports Python only. Branch lifetime, production deployment reliability and verified defect-density metrics are not implemented.
- Missing data and undefined denominators are not inferred. Churn, commit counts, ownership and collaboration statistics must not be used as direct measures of individual productivity or software quality.
- Local history and blame cache reuse depends on Git exposing its effective attribute paths (`git var GIT_ATTR_SYSTEM` and `git var GIT_ATTR_GLOBAL`) and supported history/policy conditions. On older Git versions or unsupported policies, collection falls back to recomputation. A modern Git installation may improve warm-run performance.
- Automatic dependency installation depends on supported installers, user approval, permissions and platform availability. GNU Make is optional; a compatible Chrome/Chromium renderer is only needed for PNG exports.

## Development verifications

The distribution is `github-contribution-analytics`; Python integrations import the generic package namespace:

```python
from contribution_analytics.git import analyze_repo
from contribution_analytics.metrics import summary
```

See [architecture](docs/architecture.md), [configuration](docs/configuration.md) and [privacy](docs/privacy.md) for additional implementation details.

Run the checks after installing dependencies:

```bash
.venv/bin/python -W error -m compileall -q -f src tests scripts main.py app.py
.venv/bin/python -m pytest -q -ra -W error --strict-config --strict-markers
.venv/bin/python -m ruff check --extend-select W,N,UP,B,C4,SIM,D --config 'lint.pydocstyle.convention = "pep257"' .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m ruff check --select S src scripts main.py app.py
.venv/bin/python -m coverage run -m pytest -q -ra -W error --strict-config --strict-markers
.venv/bin/python -m coverage report -m
.venv/bin/python -m coverage json
.venv/bin/python -m coverage html
```

On Windows, use `.venv\Scripts\python.exe`. The tests also enforce docstrings for every function in `app.py`, `main.py`, `src/` and `tests/`.

The GitHub Actions validation workflow runs on pushes and pull requests with Python 3.12 across Ubuntu, macOS and Windows. It installs dependencies, verifies PNG rendering, runs Ruff and executes pytest, including Streamlit integration tests. The Linux job measures package statement and branch coverage, enforces the initial combined 85% floor, and uploads JSON, XML and HTML reports. The coverage badges use actual totals from the latest successful push to `main` and are published to the dedicated `coverage-badges` branch using the workflow's built-in token. They initially show unavailable until the first successful publication. The branch contains only generated badge data; no external coverage account or secret is needed. Repository rules must permit the workflow to write that branch. Pull requests cannot publish badges. The badge reflects the last successful publication, not a failing or in-progress run.

Security lint reviews the trusted local Git, GitHub CLI, and interpreter subprocess boundaries explicitly. Targeted `noqa` comments document these shell-free invocations; they do not suppress the security rules globally or establish that arbitrary local tools or repositories are trusted.

Check the [Actions page](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/actions) for actual run results.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the project's commit standards and pull request process.

1. Set up the development environment using [Setup](#setup) and [Install and run](#install-and-run).
2. Create a focused branch, e.g. `git checkout -b feature/your-feature`.
3. Implement and test the changes. Follow the existing Python coding conventions, keep changes focused and document new metric definitions, scopes and configuration requirements.
4. Commit changes with descriptive Conventional Commit messages, e.g. `feat(metrics): add repository analytics`, `fix(git): correct history extraction` or `docs(readme): clarify setup`.
5. Push your branch (`git push origin feature/your-feature`), open a pull request describing the change and its validation, and respond to review feedback.

## Collaborators

We thank the following people who contributed to this project:

<table>
  <tr>
    <td align="center">
      <a href="#" title="defina o titulo do link">
        <img src="https://github.com/BrenoFariasdaSilva.png" width="100px;" alt="My Profile Picture"/><br>
        <sub>
          <b>Breno Farias da Silva</b>
        </sub>
      </a>
    </td>
  </tr>
</table>

## License

### Apache License 2.0

This project is licensed under the [Apache License 2.0](LICENSE). This license permits use, modification, distribution, and sublicense of the code for both private and commercial purposes, provided that the original copyright notice and a disclaimer of warranty are included in all copies or substantial portions of the software. It also requires a clear attribution back to the original author(s) of the repository. For more details, see the [LICENSE](LICENSE) file in this repository.


### Extended engineering dashboards

See [extended engineering analytics](docs/advanced-dashboards.md) for the new metric definitions, dashboard
coverage limitations, export scope and opt-in warm-run settings.
