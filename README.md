<div align="center">
  
# [GitHub-Contribution-Analytics.](https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics) <img src="https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics/blob/eb9af994aa7e9096bd8dad4bc15b91b01f38208c/.assets/Images/Github.svg"  width="3%" height="3%">

</div>

<div align="center">
  
---

GitHub Contribution Analytics is a local-first Streamlit dashboard for exploring contribution activity, source-code evolution, and Git history across configured repositories. User-supplied local repositories are read-only. URL-based repositories are cloned into a managed cache that the application refreshes; it never pushes or rewrites remote history.

Use the dashboard to examine unique commits, contributors, activity calendars and streaks, additions, deletions, churn, languages, files, modules, and current lines of code. Interactive filters support repository, contributor, date-range, and bot selection, while CSV, JSON, HTML, PNG, and ZIP exports make it easy to share or retain the resulting analysis.

---

</div>

<div align="center">

![GitHub Code Size in Bytes](https://img.shields.io/github/languages/code-size/BrenoFariasdaSilva/GitHub-Contribution-Analytics)
![GitHub Commits](https://img.shields.io/github/commit-activity/t/BrenoFariasdaSilva/GitHub-Contribution-Analytics/main)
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
![Analysis](https://img.shields.io/badge/Analysis-Git%20History-30363d)
![Repobeats Statistics](https://repobeats.axiom.co/api/embed/1baf2fdc789267d25b7a24b9755164ef7dc772e4.svg)

</div>


## Setup

Obtain the application repository and create local configuration:

```bash
git clone https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics.git
cd GitHub-Contribution-Analytics
python3 scripts/project_setup.py config
```

If Git is not installed yet, download the application archive first; the setup helper can then offer to install Git. On Windows, use `py -3 scripts/project_setup.py config` instead of the `python3` command above.

Existing installations automatically copy `config/settings.yaml` to the root on setup if the root file is missing; the old file is left intact.

Edit `settings.yaml` with repository names and exactly one `path` or `url` per entry. For example, local and remote sources can be mixed:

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

Each named tab contains its own `repositories` mapping. Tabs appear above the dashboard in case-insensitive alphabetical order. Tabs with equal case-folded names retain their YAML order. Repository names must be unique across tabs; existing top-level `repositories` settings remain supported as a single dashboard without a tab selector. Do not mix both formats. Global settings such as `timezone` and `aliases` apply to every tab.

HTTPS URLs may omit `.git`; `ssh://` and `file://` URLs are also accepted. The optional `github: OWNER/REPOSITORY` field selects the GitHub.com repository for issue and PR data and is never used as a clone source. If omitted, the collector recognizes GitHub.com URLs or the local `origin` remote automatically. Names, aliases, exclusions, timezone and bot patterns retain their existing behavior. `github_enabled: true` enables issue and PR collection (default); `false` skips setup and API calls. `ownership_enabled` independently enables committed line attribution. This local settings file is ignored by Git. Display-name precedence is runtime `--display-name`, nonempty `CONTRIBUTION_ANALYTICS_DISPLAY_NAME`, nonempty YAML `display_name`, Git origin, then the application directory. All calendar metrics use the validated `timezone` setting.

URL sources need no manual clone. The application creates full-history working clones under `data/repositories/` using a safe name and a source hash. It reuses them on later runs, fetches remote branches, and checks out the remote's current default branch in the **managed** working tree before measuring current LoC. `git log --all` still covers available branch and tag history. If refresh fails after a successful clone, analysis uses the last cached revision and prints a **stale cached data** warning; an uncached source cannot be analyzed offline. A damaged or mismatched cache is reported and left untouched for manual removal.

The distribution is `github-contribution-analytics`; Python integrations import the generic package namespace:

```python
from contribution_analytics.git import analyze_repo
from contribution_analytics.metrics import summary
```

## Requirements

- Python 3.12 or later
- Git (the setup helper can offer to install it)
- [GitHub CLI (`gh`)](https://cli.github.com/) for issue and pull request metrics; optional for Git-only analysis
- GNU Make is optional; `python scripts/bootstrap.py run` provides the same pipeline without Make.
- One or more configured local paths or remote URLs

## Install and run

`make` (equivalent to `make run`) checks Git, offers installation if missing, creates a virtual environment, installs Python dependencies, checks/installs GitHub CLI when enabled, resolves repositories, analyzes Git and GitHub data, generates exports, then starts Streamlit:

```bash
make
```

Git setup is transparent: the helper prints the selected command and asks for approval before installing. Set `AUTO_INSTALL_GIT=0` to disable it, or set `GIT_INSTALL_APPROVED=1` after reviewing the proposed command for noninteractive use. `make check-git` only checks; `make ensure-git` and `make install-git` offer installation. Linux supports available `apt-get`, `dnf`, `yum`, `pacman`, or `zypper` (with `sudo` when needed). macOS prefers Homebrew and falls back to Apple's Command Line Tools dialog. Windows supports `winget`, Chocolatey, or Scoop; Chocolatey needs an administrator terminal. Installer failures and an unusable Git after installation are reported. On Windows, a terminal restart may be needed for PATH changes.

For GitHub CLI, `make check-gh` checks the executable, `make install-gh` / `make ensure-gh` offer installation, and `make gh-login` opens the official interactive GitHub login flow. The normal `make` pipeline checks and offers to install `gh` when `github_enabled` is true. Setup reuses a working system or managed CLI instead of reinstalling it. On macOS it tries Homebrew or MacPorts; on Windows, winget, Chocolatey or Scoop; on Linux, apt, dnf, yum, pacman, zypper or apk; on FreeBSD, pkg. Package availability depends on enabled package repositories and permissions. If system installation is unavailable or fails, setup offers an official GitHub CLI release download for supported Linux, macOS and Windows architectures. It verifies the published SHA-256 checksum, tests the executable, and installs it under ignored `.tools/github-cli/`, without requiring administrator privileges. Both the setup helper and application recognize this executable, even when `gh` is not on the shell PATH.

Every installation method is printed before approval. `GH_INSTALL_APPROVED=1` approves the displayed package-manager or official-release installation methods noninteractively; `AUTO_INSTALL_GH=0` disables automatic installation. If installation is declined or fails, the normal pipeline continues with Git-only data and reports why GitHub metrics are unavailable. Other platforms without a supported package or release require manual installation from [cli.github.com](https://cli.github.com/). Authentication is never started automatically; run `make gh-login` once, then `make` (or `make analyze` to refresh the data). See the [official GitHub CLI installation instructions](https://github.com/cli/cli/blob/trunk/docs/install_linux.md) for Linux package repositories.

Python 3.12+ must be available before running Make or the direct Python bootstrap; the shell and PowerShell launchers described below can offer installation. GNU Make is required only for Make targets; the Python bootstrap avoids that dependency. On native Windows, install GNU Make separately and use the Python launcher (`py -3`), or override `PYTHON` when invoking Make. The Makefile selects `.venv/Scripts/python.exe` on Windows and `.venv/bin/python` on macOS/Linux. It uses Python for copying configuration and cleaning tool caches.

Or run the steps directly on macOS/Linux:

```bash
python3 scripts/project_setup.py ensure-git
python3 scripts/project_setup.py config
python3 -m venv .venv
.venv/bin/python -m pip install --no-user -r requirements.txt
.venv/bin/python scripts/project_setup.py ensure-configured-gh
# If GitHub data is enabled and not authenticated, run once:
python3 scripts/project_setup.py gh-login
.venv/bin/python main.py diagnostics
.venv/bin/python main.py analyze --repo all
.venv/bin/python main.py export --all
.venv/bin/python -m streamlit run app.py
```

On Windows, use `py -3` for the setup commands and `.venv\Scripts\python.exe` for the remaining commands. If Git is already installed, `python scripts/project_setup.py check-git` verifies it without attempting installation.

PNG export uses Plotly with Kaleido 1.x and requires Chrome/Chromium. Setup probes the actual renderer and offers a Chrome for Testing download through Kaleido; `make check-chrome` checks it, `make ensure-chrome` offers installation. The application reports export failures instead of generating invalid downloads.

## Commands

- `python main.py [--config PATH] analyze --repo all|CONFIGURED_NAME` — clone or refresh selected URL sources, then extract deduplicated history, current tracked-file LoC, and optional GitHub issue/PR snapshots; partial runs retain cached analytics for unselected repositories.
- `python main.py export --all` — write CSV, JSON, and HTML reports under `exports/` (legacy configuration) or separate `exports/tabs/<tab-slug>-<hash>/` directories.
- `python main.py diagnostics` — inspect local repositories and managed cache states without network access; add `--refresh` to clone or fetch remote sources and report refresh, offline, or authentication status.
- `python main.py test` — run the test suite.
- `make lint` — run Ruff.

## Dashboard

Pages cover repository activity, contributor insights, code evolution, commit patterns, a project-derived contribution calendar, current LoC and historical churn, repository comparison, languages, files/modules, collaboration, historical trends, exports, and source configuration. Charts can be filtered by repository, contributor, date range, and bot inclusion; repository colors are stable and derived from each configured name.

Switch tabs using the selector above the dashboard. The active tab is stored in the browser URL, the selected section stays the same, and repository/contributor/date/bot filters reset to the new tab defaults. Every standard chart, explorer and export is scoped to the active tab; the explicit Project Comparison page is cross-tab. CLI analysis processes all configured tabs, and CLI exports are generated separately for each tab.

The **Issues** and **Pull Requests** pages display dated opening, latest closure, and PR merge events, activity by day, repository and GitHub author, current-state totals, per-repository coverage and filtered CSV/PNG downloads. They respect the active tab, selected repositories, local timezone, date range, and bot filter. Select GitHub authors separately: Git commit identities cannot reliably be mapped to GitHub logins. Current-state totals include all creation dates for the selected authors/repositories and are labeled separately.

Every chart has a high-resolution PNG download option. **Prepare all PNG assets (ZIP)** renders and packages the available local-data charts for the selected filters (GitHub page charts have individual PNG downloads). Charts and PNGs use the active light or dark theme with the same explicit colors; repository colors and chart-specific scales remain intact.

## Metric definitions

- **Unique commits** — SHA-deduplicated commits reachable from all available refs.
- **Historical additions, deletions, and churn** — Git `--numstat` for ordinary commits only; merge commits are excluded to avoid misleading churn.
- **Current LoC** — physical lines in Git-tracked, readable source files after configured exclusions; it is not historical additions.
- **Activity calendar** — local Git authored commits in the configured timezone; it is not GitHub's official contribution calendar.
- **Identity** — author and committer are retained separately. Contributors are canonicalized only through exact email/name aliases in `settings.yaml`.
- **Ownership** — disabled by default. Future Git blame data represents surviving-line attribution, not responsibility or quality.
- **Commit timing** — local author timestamp distributions and intervals; they do not measure time spent programming.
- **Repository comparison** — filtered commit, contributor, activity-day, LoC, churn, and Conventional Commit adoption figures; higher values are not quality rankings.

## Privacy and GitHub API

Local path sources are read-only. Managed URL clones may be fetched and checked out, but no remote is pushed or modified. Git history from public repositories requires no GitHub login; API analytics for public and private repositories use an authenticated GitHub CLI. Private sources use your existing SSH keys, SSH agent, or Git credential helper; credentials in configured HTTPS URLs are rejected, and Git failure output does not echo URLs or credentials. Existing Git authentication and TLS/SSH verification remain in force. Generated data stays in this project, and local settings, caches, and generated CSV/JSON/HTML/PNG files are ignored. Git-only analysis works offline for local sources and previously cached remotes, with stale remote data explicitly reported. Public JSON metadata excludes absolute local repository paths, and report text is HTML-escaped.

To enable GitHub.com issue and PR analytics, keep `github_enabled: true` and authenticate the [GitHub CLI](https://cli.github.com/):

```bash
make gh-login
make
```

If `gh` is already on your system PATH, `gh auth status --hostname github.com` and `gh auth login --hostname github.com` also work. Existing `GH_TOKEN` / `GITHUB_TOKEN` environment authentication is supported by `gh`; never put credentials in `settings.yaml`. The account/token needs read access to the configured repositories, including Issues and Pull requests permissions for fine-grained tokens; organization SSO authorization may be necessary. No API writes, PR creation or issue updates occur.

The collector uses `gh api --paginate` with `state=all` and `per_page=100` for repository issues and pulls, not the default limited search results. It excludes PR entries returned by the issues endpoint, deduplicates by repository-local number, and separates merged PRs from PRs closed without merging. A successful empty result is zero; failed requests, rate limits, missing auth and inaccessible or disabled endpoints are reported as unavailable, never as zero. Each endpoint is collected independently. The cache stores minimal fields (number, author login, bot flag, state and timestamps; no title/body/comments or credentials) and collection timestamps. Rerun `make analyze` to refresh; `make` also refreshes all configured repositories. A failed refresh does not retain stale counts for that endpoint. Partial analysis of a single repository preserves unselected repositories' cached snapshots and their timestamps.

CLI CSV/JSON exports include `github_issues`, `github_pull_requests` and their `_events` and `_coverage` variants; HTML and `analysis_metadata.json` include snapshot totals and explicit coverage. Exports are scoped to each tab. GitHub event dates use the configured timezone; closures and merges are grouped by the original author's login, not the actor who closed or merged the item. Counts are per configured repository (configuring the same GitHub remote twice counts it twice). GitHub issue/PR metadata may be private: review generated files before sharing. GitHub.com is supported; other hosts are not inferred. `github_enabled: false` hides cached GitHub data and prevents API calls, while preserving Git-only analytics.

## Limitations

History is collected in bulk with one `git log` call per repository and cached in `data/processed`. Managed clones use full history; existing shallow local repositories are flagged in metadata. Current LoC skips binary, unreadable, and symlinked tracked files. Rename detection is limited to Git's `numstat` output. GitHub lifecycle data comes from current issue/PR snapshots, not a full timeline: repeated reopen/close cycles, historical state and closing/merging actors are not collected; optional merged-PR review-event enrichment and reviewer-to-author network coverage are described below. Branch lifetime remains unimplemented; unavailable data is never inferred. Automatic dependency installation depends on a supported installer and user approval; GNU Make is optional when using the portable bootstrap.

## Development verifications

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
```

The tests also enforce docstrings for every function in `app.py`, `main.py`, `src/`, and `tests/`.

## Contributing

Contributions are what make the open-source community such an amazing place to learn, inspire, and create. Any contributions you make are **greatly appreciated**. If you have suggestions for improving the code, your insights will be highly welcome.
In order to contribute to this project, please follow the guidelines below or read the [CONTRIBUTING.md](CONTRIBUTING.md) file for more details on how to contribute to this project, as it contains information about the commit standards and the entire pull request process.
Please follow these guidelines to make your contributions smooth and effective:

1. **Set Up Your Environment**: Ensure you've followed the setup instructions in the [Setup](#setup) section to prepare your development environment.

2. **Make Your Changes**:
   - **Create a Branch**: `git checkout -b feature/YourFeatureName`
   - **Implement Your Changes**: Make sure to test your changes thoroughly.
   - **Commit Your Changes**: Use clear commit messages, for example:
     - For new features: `git commit -m "FEAT: Add some AmazingFeature"`
     - For bug fixes: `git commit -m "FIX: Resolve Issue #123"`
     - For documentation: `git commit -m "DOCS: Update README with new instructions"`
     - For refactorings: `git commit -m "REFACTOR: Enhance component for better aspect"`
     - For snapshots: `git commit -m "SNAPSHOT: Temporary commit to save the current state for later reference"`
   - See more about crafting commit messages in the [CONTRIBUTING.md](CONTRIBUTING.md) file.

3. **Submit Your Contribution**:
   - **Push Your Changes**: `git push origin feature/YourFeatureName`
   - **Open a Pull Request (PR)**: Navigate to the repository on GitHub and open a PR with a detailed description of your changes.

4. **Stay Engaged**: Respond to any feedback from the project maintainers and make necessary adjustments to your PR.

5. **Celebrate**: Once your PR is merged, celebrate your contribution to the project!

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

### Churn & Rework: normalized churn

The Churn & Rework page reports additions, deletions, net growth, ordinary-commit churn,
churn per repository/commit observation, calendar day, active day, contributor and 1,000 current
physical lines, relative churn and deletion ratio. Undefined denominators are unavailable, not zero.
Historical churn divided by current tracked LoC is a proxy, not historical codebase size.
Ordinary churn excludes merges; repository observations intentionally count shared SHAs in each repository.
File exclusions are applied to numstat, including both sides of renames (cross-boundary renames are omitted).
Refresh all repositories (`make analyze`) after upgrading the cache schema.

Repository concentration reports each repository's share of churn, cumulative Pareto share,
largest share and HHI (sum of squared shares on a 0–1 scale). Zero total churn is undefined.

Project Comparison uses a separate shared date range and bot policy across configured tabs.
Groups with missing or old-schema repository data show coverage rather than misleading zeros.
Sidebar repository/contributor selections do not affect cross-tab comparisons.

### Optional line-level rework

Set `rework_enabled: true` and run `make analyze`. This separate model replays default-ref
first-parent tree transitions, including merge integration changes, using committer timestamps.
It tracks exact UTF-8 non-NUL regular-file lines via sequence matching and Git rename detection.
Moves within a file can be classified as removal/addition; binary, non-UTF-8 and nonregular files
are outside scope. Crossing an exclusion boundary changes the measured population.
Recent rework = removed lines introduced within the selected number of elapsed 24-hour days /
all removed lines during the selected period. It is a proxy, not evidence of wasted effort.
The contributor/bot filters do not apply to delivered-history provenance. Shallow or nonmonotonic
histories are unavailable. Incremental cache stores line-origin IDs, not source contents; history
rewrites/config changes rebuild the cache. It can be large and expensive on initial analysis.

Code survival uses the same provenance: introduced lines surviving at 7, 14, 21, 30, 60 and
90 days divided by introductions with complete follow-up. Cohort rework is its complement.
The analysis end and collection snapshot cap follow-up; horizon-specific denominators are shown.
Half-life uses a fixed population with 90-day follow-up and reports the first elapsed time at
which at least half the lines have been removed; otherwise it is not reached or unavailable.

File/module hotspots report ordinary nonbinary changed-line totals, unique commits,
contributors, additions, deletions and net growth, grouped by repository plus path/directory.
Historical names are preserved; renames are not retroactively collapsed into one filename.

Churn by Conventional Commit type groups additions, deletions, ordinary commit observations
and churn share, including nonconventional messages. Message labels are not verified intent.

### Optional GitHub correlations

Enable `github_deep_enabled: true` (and `github_enabled`) and refresh. For merged PRs,
collect size, exact merge SHA, first submitted review latency, review span and changes-requested
review events. Review events are not revision rounds. Requests are read-only, but can be numerous.
PRs are joined to mature first-parent line cohorts only by exact merge SHA; rebases, missing
commits, zero introductions and incomplete follow-up can be unmatched. Report matched sample
size and Spearman rank correlation, not a causal effect. Explicit Git-generated revert references
are a lower-bound proxy, not all reverts. Bug issues are GitHub issues currently labelled `bug`,
opened in the selected interval (not historical label events). Published release windows count
ordinary `fix`-labelled commits in the next 30 days only when the full window is selected; windows
can overlap and commit labels are not verified bugs. Coverage is reported separately.


The optional historical size series records physical UTF-8 text lines at first-parent snapshots;
relative churn divides first-parent additions plus removals by pre-period LoC (undefined for an
empty baseline). The ordinary all-ref numerator is never mixed with this denominator. Rework
hotspots group removed-line events by repository and historical path/directory. Project Comparison
includes 21-day line-weighted survival and rework and date-filtered PR/issue lifecycle events
when all selected repositories have coverage for that source. Shallow and stale repositories
are identified; current LoC may include uncommitted tracked changes in local sources.

CLI advanced CSV/JSON reports are generated alongside existing tab exports with scope and
coverage tables. Cross-tab comparison is explicitly written to `exports/comparison/`, not
inside an individual tab. CLI uses one common range from the earliest observed history through
today, with bots included; dashboard downloads reflect their respective page filters. Optional
provenance and deep GitHub data are local, ignored caches and are omitted from public metadata.
Review private-repository aggregate exports before sharing.

### Portable setup without Make

Install Python 3.12+ using your OS package manager or python.org, then run
`python3 scripts/bootstrap.py run` (Windows: `py -3 scripts/bootstrap.py run`).
The helper creates the virtual environment, offers Git/gh installation, installs Python packages,
and offers browser setup if the actual PNG rendering probe fails. The direct Python bootstrap needs a compatible interpreter; the OS launchers below can offer
installation first. On unsupported platforms,
install Git, gh and Chrome/Chromium manually; permissions, network access and supported browser
architectures are required. `AUTO_INSTALL_CHROME=0` disables the optional download;
`CHROME_INSTALL_APPROVED=1` pre-approves it. A missing browser does not block Git analytics.
Use `BROWSER_PATH` for a supported manually installed browser. Authentication is always explicit.

### Git history scope

Set `history_scope` to `all_refs` (legacy default), `default_branch`, `head`, or `first_parent`.
Reanalyze every repository after changing scope. Ordinary numstat excludes merges even in
first-parent mode; delivered-tree line provenance remains its separate default-ref model.

### File classification

`file_scope: all` preserves legacy inclusion. Choose `source` or `source_and_tests` to exclude
non-source/generated paths consistently in numstat, current LoC and provenance. Extend
`generated_patterns` with filename/path globs. Classification is heuristic and rename crossings
are excluded from ordinary churn if either side is excluded. Reanalyze after changing settings.

Enable `ownership_enabled: true` for committed default-ref surviving-line attribution.
Results are cached by head and settings; blame attribution is not architectural ownership.

### GitHub Actions analytics

Set `github_actions_enabled: true` and `github_enabled: true`; authenticate gh and refresh.
Actions reads retained workflow-run records and uses latest attempt metadata. Success rates
exclude neutral/skipped/cancelled conclusions; elapsed time uses updated_at as a proxy.
No job logs, deployment claims or flaky-test claims are collected.

### Python static code quality

Set `code_quality_enabled: true` and refresh. The standard-library AST collector measures
function decision complexity, length and docstring presence in committed Python files.
Unsupported languages and parse failures are reported, not treated as zero. No code is executed.
Complexity is an explicit AST-based approximation, not cognitive complexity or a maintainability score.

For a machine without Python, run `sh scripts/bootstrap.sh` on supported POSIX systems or
`powershell -File scripts/bootstrap.ps1` on Windows. These entry points offer an OS package-manager
installation, verify Python >= 3.12, then use the portable pipeline. Review the command before approval;
`PYTHON_INSTALL_APPROVED=1` is the explicit noninteractive approval. Distribution package availability,
network access, platform support and privileges vary; unsupported systems receive manual instructions.
GNU Make is never required with these launchers.

### Metric definitions and coverage

Open Metric Definitions for the metric-family catalog, history coverage and optional collector settings.
New research tables share a calculation registry between UI and CSV/JSON exports. Their scopes,
prerequisites and coverage states are explicit; unavailable data is not zero.

Issue lifecycle tables summarize observed latest-closure durations and open age at snapshot time.
The net latest-event count is not a reconstructed historical backlog (reopen timelines are absent).

PR lifecycle and review tables include merged/resolved shares, cycle and review duration quantiles,
size and unreviewed-merge proportions for observed reviews. Approval times describe submitted
review events, not branch-protection satisfaction; change-request counts are not revision rounds.

Temporal file and directory coupling uses repository-local ordinary commit sets, Jaccard and
conditional probabilities. A pair needs at least two co-changes. Commits touching over 100
entities are excluded from both numerator and denominator; cross-repository coupling is not inferred.

Weekly churn anomalies use a trailing eight-complete-week median and MAD. The robust score
requires nonzero MAD; the warm-up and undefined baseline are not marked normal or anomalous.

Kaplan–Meier estimates weight the observed line counts and right-censor survivors at the earlier
of the selected end or collection timestamp. No independence-based confidence interval is reported
because lines within commits/files are dependent; the existing mature-cohort tables remain available.

Shared-file contributor edges use distinct paths. Directed review edges count distinct merged PRs
per reviewer/author pair; reviewer identity is optional deep GitHub data. This is a descriptive
network, not evidence of actual knowledge, effort or team performance.
