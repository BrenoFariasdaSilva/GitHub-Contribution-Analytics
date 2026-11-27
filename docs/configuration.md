# Configuration

Copy `settings.example.yaml` to ignored `settings.yaml`, then list one or more named local Git repositories. Names are arbitrary and are selected with `main.py analyze --repo NAME`.

An explicit `--config` path takes precedence over `CONTRIBUTION_ANALYTICS_CONFIG`, followed by the default local settings file. `CONTRIBUTION_ANALYTICS_DISPLAY_NAME` supplies an optional application-title override.

Setup copies an existing legacy `config/settings.yaml` to the root when the root file is absent; it never overwrites existing settings or deletes the legacy file. An environment-selected settings file is not overwritten or generated.

## Repository tabs

Use `tabs: {Tab name: {repositories: {repo-name: {path: /local/path}}}}` to group sources. Each tab must have at least one repository. Repository names must be globally unique and each source must have exactly one `path` or `url`. The legacy top-level `repositories` format still works, but cannot be combined with `tabs`. Global options apply to every tab.

`analyze --repo all` processes every configured repository, and `analyze --repo NAME` still works. `export --all` creates separate reports under `exports/tabs/` when tabs are configured. Tabs are displayed in case-insensitive alphabetical order, retaining YAML order for names that compare equally. The dashboard tab selector scopes all analytics and resets data-dependent filters on a switch.
