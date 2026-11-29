# Configuration

Copy `settings.example.yaml` to ignored `settings.yaml`, then list one or more named local Git repositories. Names are arbitrary and are selected with `main.py analyze --repo NAME`.

An explicit `--config` path takes precedence over `CONTRIBUTION_ANALYTICS_CONFIG`, followed by the default local settings file. `CONTRIBUTION_ANALYTICS_DISPLAY_NAME` supplies an optional application-title override.

Setup copies an existing legacy `config/settings.yaml` to the root when the root file is absent; it never overwrites existing settings or deletes the legacy file. An environment-selected settings file is not overwritten or generated.

## Repository tabs

Use `tabs: {Tab name: {repositories: {repo-name: {path: /local/path}}}}` to group sources. Each tab must have at least one repository. Repository names must be globally unique and each source must have exactly one `path` or `url`. The legacy top-level `repositories` format still works, but cannot be combined with `tabs`. Global options apply to every tab.

`analyze --repo all` processes every configured repository, and `analyze --repo NAME` still works. `export --all` creates separate reports under `exports/tabs/` when tabs are configured. Tabs are displayed in case-insensitive alphabetical order, retaining YAML order for names that compare equally. The dashboard tab selector scopes all analytics and resets data-dependent filters on a switch.

## GitHub issue and pull request analytics

`github_enabled: true` (default) enables collection through the [GitHub CLI](https://cli.github.com/). `make` offers to install it when missing; `make gh-login` authenticates interactively. Set `github_enabled: false` to skip installation and collection and hide previously cached GitHub records. Set `AUTO_INSTALL_GH=0` to skip automatic installation or `GH_INSTALL_APPROVED=1` to approve the documented installer methods noninteractively.

For each repository, the explicit `github: OWNER/REPOSITORY` mapping overrides the automatically discovered GitHub.com clone URL or local `origin`. Use the actual remote identifier for forks or repositories with SSH host aliases. No remote identity is guessed from folder names. `ownership_enabled` is independent of this feature.

The Issues and Pull Requests pages use the selected tab, repositories, event dates and bot filter. Their GitHub author selector uses logins rather than Git commit identities. Counts distinguish unavailable data from zero, and partial collection is shown with per-repository coverage and snapshot timestamps. CLI exports are scoped to each tab.

## Performance controls

- `github_workers: 1` controls concurrent merged-PR enrichment (1–4). Reduce it if GitHub rate limits requests.
- `github_pr_cache_hours: 0` disables reuse of mutable PR enrichment. A positive value (up to 720 hours) enables bounded reuse of successful observations when the fresh PR revision and authenticated identity match. Review edits or dismissals may not update the PR revision, so this is not a guarantee of real-time freshness.

All local collector caches are automatically validated; `make refresh` bypasses their reuse, while `make serve` only opens previously processed results. Changing measurement settings still requires analysis before comparing results. See the README for timing output and cache limitations.

## Optional metric availability in the dashboard

Disabled collectors display copyable top-level YAML settings in the affected metric section.
Save the active settings file, run `make analyze`, then reload the dashboard. Run `make export`
for refreshed report files. A configured collector is not necessarily a successful collection:
check per-repository coverage, authentication and history completeness when data is unavailable.

- `rework_enabled: true` enables line rework, historical LoC, survival, half-life and rework hotspots.
- `github_enabled: true` enables issue and pull request activity; authenticate with `make gh-login`.
- `github_deep_enabled: true` also requires `github_enabled: true` for PR details/reviews, bug labels and releases.
- PR size versus line rework requires all three flags above.
- `ownership_enabled: true` enables committed default-ref blame attribution.

Configuration / Data Sources lists configured capabilities; Project Comparison and Export Reports
also display the required settings when their optional metrics are disabled.

### Uncached optimized collection

`make refresh-fast` bypasses persisted observations and rebuilds reports while allowing GraphQL
PR enrichment. `make analyze-fresh-fast` performs only collection. `make refresh` retains the
REST reference path. All modes populate enabled caches; no metric or history scope is reduced.

Optimized collection schedules previously expensive repositories first (timing hints only), overlaps
independent local and network stages, and keeps the configured global API ceiling. A throttle reduces
active concurrency until successful requests permit recovery. GraphQL population collection in the
optimized fresh mode falls back to REST on incomplete identities, labels, or pages. The standard
processed CSV/JSON formats and atomic snapshot publication remain unchanged.


### Bounded GitHub snapshot reuse

`github_snapshot_cache_minutes` and `github_actions_cache_minutes` default to `0`. Set an integer from 0 to 60
to opt into bounded-age reuse. See [extended engineering analytics](advanced-dashboards.md#warm-runs).
