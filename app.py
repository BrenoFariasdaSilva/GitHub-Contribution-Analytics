"""Render the local Streamlit contribution analytics dashboard."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from time import perf_counter

import pandas as pd
import plotly.express as px
import plotly.io as pio
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from contribution_analytics.analytics import (
    active_day_count,
    activity_by_period,
    commit_intervals,
    commit_timing,
    contributor_ranking,
    localized_timestamps,
    repository_colors,
    repository_comparison,
)
from contribution_analytics.branding import resolve_branding
from contribution_analytics.calendar_charts import commit_timing_figure, contribution_calendar
from contribution_analytics.charts import (
    chart_has_observations,
    chart_identity,
    configure_chart_colors,
    contributor_rank_bar,
    figure_bundle_signature,
    figures_zip,
    png_bytes,
    style_chart,
)
from contribution_analytics.churn import churn_by_repository, churn_by_type, churn_metrics, concentration
from contribution_analytics.comparison import compare_tabs
from contribution_analytics.config import config_path, load_config
from contribution_analytics.contributor_activity import (
    activity_sources,
    available_logins,
    contributor_activity,
    is_bot_login,
    noreply_logins,
)
from contribution_analytics.contributor_activity_chart import activity_overview_figure
from contribution_analytics.correlation import pr_correlations, spearman_size_rework
from contribution_analytics.dashboards import DASHBOARDS
from contribution_analytics.disk_cache import fingerprint
from contribution_analytics.feature_status import feature_status, missing_settings, settings_yaml
from contribution_analytics.file_classification import classification_signature
from contribution_analytics.git import load_data
from contribution_analytics.github import KINDS, filter_events, github_events, snapshot_data, snapshot_summary
from contribution_analytics.hotspots import hotspots as churn_hotspots
from contribution_analytics.metrics import (
    commit_daily,
    contribution_streaks,
    filter_commits,
    initial_repositories,
    summary,
)
from contribution_analytics.performance import PerformanceRun, recent_performance
from contribution_analytics.privacy import public_metadata
from contribution_analytics.project_overlap import project_overlap
from contribution_analytics.research import SPECS, MetricContext, definitions, history_coverage, table_state
from contribution_analytics.research_charts import research_figure
from contribution_analytics.rework import historical_sizes, provenance_data, recent_rework, rework_hotspots
from contribution_analytics.snapshots import exclusive_lock, snapshot_path
from contribution_analytics.startup_policy import source_signature
from contribution_analytics.survival import HORIZONS, half_life, survival_table
from contribution_analytics.workspaces import (
    matching_file_changes,
    repository_tabs,
    resolve_tab,
    scope_data,
    switch_tab,
    tab_export_dir,
)

CONFIG_PATH = config_path(None, ROOT)
CONFIG = load_config(CONFIG_PATH)
TIMEZONE = str(CONFIG["timezone"])
BRANDING = resolve_branding(ROOT, configured_name=str(CONFIG["display_name"]))
st.set_page_config(page_title=BRANDING.title, page_icon="📊", layout="wide")


TABS = repository_tabs(CONFIG)


def change_tab() -> None:
    """Reset data-dependent filters before rendering another repository group."""
    switch_tab(TABS, st.session_state, st.query_params)


active_tab = resolve_tab(TABS, st.query_params.get("tab"))
if "tabs" in CONFIG:
    # Use the existing space above the dashboard for the tab navigation.
    st.markdown(
        "<style>[data-testid='stMainBlockContainer'], [data-testid='stAppViewBlockContainer'], "
        ".main .block-container { padding-top: 3.25rem; }</style>",
        unsafe_allow_html=True,
    )
    active_tab = (
        st.segmented_control(
            "Repository tabs",
            list(TABS),
            default=active_tab,
            key="tab_selector",
            on_change=change_tab,
            label_visibility="collapsed",
        )
        or active_tab
    )
    if st.query_params.get("tab") != active_tab:
        st.query_params["tab"] = active_tab
    st.divider()

export_dir = tab_export_dir(ROOT, CONFIG, active_tab)
download_slug = f"{BRANDING.slug}-{export_dir.name}" if "tabs" in CONFIG else BRANDING.slug


@st.cache_data(max_entries=4, show_spinner=False)
def data(cache_version: tuple, folder: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict[str, object]]]:
    """Load the dashboard data, invalidating Streamlit's cache when analysis files change."""
    return load_data(Path(folder))


@st.cache_data(max_entries=12, show_spinner=False)
def scoped_data(version: tuple, repositories: tuple, _frames: tuple):
    """Reuse tab-scoped immutable frames, keyed by generation and ordered repository set."""
    return scope_data(*_frames, list(repositories))


try:
    cache_dir = snapshot_path(ROOT / "data" / "processed")
    cache_version = (
        str(cache_dir),
        *((cache_dir / name).stat().st_mtime_ns for name in ("commits.csv", "files.csv", "loc.csv", "metadata.json")),
    )
    all_commits, all_files, all_loc, all_metadata = data(cache_version, str(cache_dir))
    commits, file_changes, loc, metadata = scoped_data(
        cache_version, tuple(TABS[active_tab]), (all_commits, all_files, all_loc, all_metadata)
    )
except (FileNotFoundError, ValueError):
    st.error("No processed data. Run `python main.py analyze --repo all` first.")
    st.stop()

if any(
    (
        item.get("history_scope", "all_refs") != CONFIG["history_scope"]
        or item.get(
            "file_classification",
            classification_signature(
                {"exclude_dirs": CONFIG["exclude_dirs"], "exclude_files": CONFIG["exclude_files"]}
            ),
        )
        != classification_signature(CONFIG)
    )
    for item in all_metadata
):
    st.error("Cached history/file scope differs from settings. Run `make analyze` for all repositories.")
    st.stop()

if any(
    item.get("source_signature") is not None
    and (
        item["name"] not in CONFIG["repositories"]
        or item["source_signature"] != source_signature(CONFIG["repositories"][item["name"]], CONFIG)
    )
    for item in all_metadata
):
    st.error("Cached repository configuration differs from settings. Run `make analyze` for all repositories.")
    st.stop()


@st.fragment(run_every="2s")
def refresh_status() -> None:
    """Display the local worker phase and reload after an atomically published generation."""
    try:
        current = snapshot_path(ROOT / "data" / "processed")
        if current != cache_dir:
            st.rerun()
        status_path = ROOT / "data" / "cache" / "refresh-status.json"
        status = json.loads(status_path.read_text(encoding="utf-8"))
        if status.get("stage") in {"analyzing", "exporting"}:
            try:
                with exclusive_lock(ROOT / "data" / "cache" / "refresh.lock"):
                    st.warning("A previous local refresh was interrupted. Showing the last complete snapshot.")
            except RuntimeError:
                st.info(f"Local refresh: {status['stage']}. Showing the last complete analysis snapshot.")
        elif status.get("stage") == "failed":
            st.warning("Local refresh failed; previous complete analysis retained. See the terminal.")
    except (OSError, ValueError, TypeError):
        pass


if CONFIG["startup_mode"] == "stale_while_revalidate":
    refresh_status()

page_titles = {
    "Overview": BRANDING.title,
    "Contributions Calendar": "Project-derived activity calendar",
    "Contributors": "Contributor comparison",
    "Git Commits": "Git commits",
    "Lines of Code": "Current codebase size vs historical churn",
    "Code Ownership": "Code ownership",
    "Pull Requests": "Pull Requests",
    "Issues": "Issues",
    "Repository Comparison": "Repository comparison",
    "Project Comparison": "Project comparison",
    "Languages": "Languages",
    "Files and Modules": "Files and modules",
    "Collaboration": "Collaboration",
    "Historical Trends": "Historical trends",
    "Data Explorer": "Data explorer",
    "Export Reports": "Export reports",
    "Configuration / Data Sources": "Configuration / data sources",
    "Repository Activity": "Repository activity",
    "Contributor Insights": "Contributor insights",
    "Code Evolution": "Code evolution and churn",
    "Churn & Rework": "Churn & Rework",
    "Commit Patterns": "Commit patterns",
    "Metric Definitions": "Metric definitions and coverage",
    "CI / CD": "GitHub Actions reliability",
    "Code Quality": "Static Python code quality",
    **{name: name for name in DASHBOARDS},
}
pages = list(page_titles)
available_repos = sorted(TABS[active_tab], key=str.casefold)
available_people = sorted(commits.contributor.dropna().unique())
url_page = st.query_params.get("page", "Overview")
initial_page = url_page if url_page in pages else "Overview"
url_repos = [value for value in st.query_params.get_all("repo") if value in available_repos]
url_people = [value for value in st.query_params.get_all("contributor") if value in available_people]


@st.cache_data(max_entries=24, show_spinner=False)
def date_bounds(
    version: tuple,
    repositories: tuple,
    timezone: str,
    today,
    github_enabled: bool,
    actions_enabled: bool,
    rework_enabled: bool,
    _commits,
    _metadata,
):
    """Cache the available calendar extent for each snapshot, tab and collector policy."""
    local_dates = pd.to_datetime(_commits.author_date, utc=True).dt.tz_convert(timezone).dt.date
    # GitHub activity may predate or follow Git history (or exist without any local commits).
    known_dates = local_dates.dropna().tolist()
    for kind in KINDS:
        github_records, _ = snapshot_data(_metadata, list(repositories), kind, github_enabled)
        known_dates.extend(github_events(github_records, kind, timezone).date.tolist())
    if github_enabled and actions_enabled:
        for item in _metadata:
            known_dates.extend(
                pd.Timestamp(row["created_at"]).tz_convert(timezone).date()
                for row in item.get("actions", {}).get("records", [])
            )
    if rework_enabled:
        for item in _metadata:
            provenance = item.get("rework", {})
            if provenance.get("state") == "available":
                known_dates.extend(
                    pd.Timestamp(value, unit="s", tz="UTC").tz_convert(timezone).date()
                    for value in [provenance["observed_at"], *[r["at"] for r in provenance.get("cohorts", [])]]
                )
    return (min(known_dates), max(known_dates)) if known_dates else (today, today)


today = pd.Timestamp.now(tz=TIMEZONE).date()
minimum, maximum = date_bounds(
    cache_version,
    tuple(available_repos),
    TIMEZONE,
    today,
    CONFIG["github_enabled"],
    CONFIG["github_actions_enabled"],
    CONFIG["rework_enabled"],
    commits,
    metadata,
)
try:
    initial_dates = (
        pd.Timestamp(st.query_params.get("start", minimum)).date(),
        pd.Timestamp(st.query_params.get("end", maximum)).date(),
    )
    if not minimum <= initial_dates[0] <= initial_dates[1] <= maximum:
        initial_dates = (minimum, maximum)
except (TypeError, ValueError):
    initial_dates = (minimum, maximum)


def filter_key(name: str) -> str:
    """Give each tab activation fresh filter widgets, even when options overlap."""
    if "tabs" not in CONFIG:
        return name
    return f"{name}:{export_dir.name}:{st.session_state.get('tab_generation', 0)}"


def persist_page() -> None:
    """Persist the selected section independently of data-dependent widgets."""
    st.query_params["page"] = st.session_state["page_selector"]


def persist_navigation() -> None:
    """Make browser reload restore dashboard scope without server-side state."""
    current_dates = st.session_state[filter_key("date_range_filter")]
    st.query_params["repo"] = st.session_state[filter_key("repository_filter")]
    st.query_params["repos"] = "none" if not st.session_state[filter_key("repository_filter")] else "selected"
    st.query_params["contributor"] = st.session_state[filter_key("contributor_filter")]
    st.query_params["humans"] = "1" if st.session_state[filter_key("human_filter")] else "0"
    if len(current_dates) == 2:
        st.query_params["start"] = current_dates[0].isoformat()
        st.query_params["end"] = current_dates[1].isoformat()


with st.sidebar:
    page = st.radio("Section", pages, index=pages.index(initial_page), key="page_selector", on_change=persist_page)
    selected_repos = st.multiselect(
        "Repositories",
        available_repos,
        default=initial_repositories(available_repos, url_repos, st.query_params.get("repos") == "none"),
        key=filter_key("repository_filter"),
        on_change=persist_navigation,
    )
    selected_people = st.multiselect(
        "Contributors",
        available_people,
        default=url_people,
        key=filter_key("contributor_filter"),
        on_change=persist_navigation,
    )
    human_only = st.checkbox(
        "Human contributors only",
        value=st.query_params.get("humans", "1") == "1",
        key=filter_key("human_filter"),
        on_change=persist_navigation,
    )
    dates = st.date_input(
        "Date range",
        value=initial_dates,
        min_value=minimum,
        max_value=maximum,
        key=filter_key("date_range_filter"),
        on_change=persist_navigation,
    )


if st.query_params.get("page") != page:
    st.query_params["page"] = page
st.title(page_titles[page])
if len(dates) != 2:
    st.info("Select both the start and end of the date range.")
    st.stop()


@st.cache_data(max_entries=24, show_spinner=False)
def filtered_data(
    version: tuple,
    tab_repositories: tuple,
    repositories: tuple,
    contributors: tuple,
    start,
    end,
    humans: bool,
    timezone: str,
    _frames: tuple,
):
    """Reuse identical filter selections without hashing or mutating large source frames."""
    source_commits, source_files, source_loc = _frames
    selected = filter_commits(
        source_commits, list(repositories), list(contributors) or None, start, end, humans, timezone
    )
    return selected, matching_file_changes(source_files, selected), source_loc[source_loc.repo.isin(repositories)]


filter_scope = (
    cache_version,
    tuple(TABS[active_tab]),
    tuple(selected_repos),
    tuple(selected_people),
    dates[0],
    dates[1],
    human_only,
    TIMEZONE,
)
filtered, filtered_files, filtered_loc = filtered_data(*filter_scope, (commits, file_changes, loc))
color = repository_colors(available_repos)


section_figures: list[tuple[str, object]] = []
section_figure_digests: list[tuple[str, str]] = []


@st.cache_data(max_entries=64, show_spinner=False)
def cached_png(figure_json: str) -> bytes:
    """Cache the exact styled figure's PNG bytes in bounded server memory."""
    return png_bytes(pio.from_json(figure_json))


def chart(fig, title: str) -> None:
    """Render a chart and offer PNG generation without blocking every dashboard rerun."""
    if not chart_has_observations(fig):
        st.info(f"{title}: no plottable observations in the selected scope.")
        return
    style_chart(fig, title, plotly_theme())
    identity = chart_identity(active_tab, page, title)
    st.plotly_chart(fig, width="stretch", theme=None, key=f"chart-{identity}")
    filename = f"{download_slug}-{re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')}.png"
    figure_json = fig.to_json()
    digest = hashlib.sha256(figure_json.encode()).hexdigest()
    section_figures.append((title, fig))
    section_figure_digests.append((title, digest))
    if CONFIG["png_on_demand"]:
        key = f"prepared-{identity}"
        if st.button(f"Prepare PNG — {title}", key=f"prepare-{identity}"):
            st.session_state[key] = digest
        if st.session_state.get(key) != digest:
            return
    try:
        image = cached_png(figure_json)
    except (RuntimeError, ValueError) as error:
        st.caption(f"PNG export unavailable: {error}")
    else:
        st.download_button(f"Download PNG — {title}", image, filename, "image/png", key=f"png-{identity}")


def period_strings(values: pd.Series, frequency: str) -> pd.Series:
    """Format periods in project timezone without pandas timezone-loss warnings."""
    return values.dt.tz_convert(TIMEZONE).dt.tz_localize(None).dt.to_period(frequency).astype(str)


def plotly_theme() -> str:
    """Keep rendered charts and downloaded PNGs in active Streamlit theme."""
    return "plotly_dark" if st.context.theme.type == "dark" else "plotly_white"


configure_chart_colors(plotly_theme())


def add_figure(figures: list[tuple[str, object]], title: str, figure: object) -> None:
    """Apply common styling and retain a figure for ZIP export."""
    if chart_has_observations(figure):
        figures.append((title, style_chart(figure, title, plotly_theme())))


def all_figures(
    commits_data: pd.DataFrame, files_data: pd.DataFrame, loc_data: pd.DataFrame
) -> list[tuple[str, object]]:
    """Build every local-data visualization for a single ZIP export."""
    figures: list[tuple[str, object]] = []
    daily = commit_daily(commits_data, TIMEZONE)
    weekly = (
        commits_data.assign(week=period_strings(commits_data.author_date, "W"))
        .groupby("week", as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    ranks = (
        commits_data.groupby("contributor", as_index=False)
        .agg(commits=("sha", "nunique"), churn=("additions", "sum"))
        .sort_values("commits", ascending=False)
    )
    add_figure(figures, "Commit activity by day", px.line(daily, x="date", y="commits", markers=True))
    add_figure(figures, "Commit activity by week", px.bar(weekly, x="week", y="commits"))
    add_figure(
        figures,
        "Contributors by commits and additions",
        px.bar(ranks, x="contributor", y="commits", color="churn", color_continuous_scale="Teal"),
    )
    calendar_years = localized_timestamps(commits_data, TIMEZONE).dt.year
    calendar_year = int(calendar_years.max())
    calendar_daily = commit_daily(commits_data[calendar_years == calendar_year], TIMEZONE)
    add_figure(
        figures,
        f"{calendar_year} authored commits per day",
        contribution_calendar(calendar_daily, calendar_year, *dates, theme=plotly_theme()),
    )
    ranking = commits_data.groupby("contributor", as_index=False).agg(
        commits=("sha", "nunique"),
        additions=("additions", "sum"),
        deletions=("deletions", "sum"),
        files=("files_changed", "sum"),
        active_days=("author_date", lambda x: active_day_count(x, TIMEZONE)),
    )
    activity = (
        commits_data.assign(month=period_strings(commits_data.author_date, "M"))
        .groupby(["month", "contributor"], as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    languages = files_data.groupby(["contributor", "language"], as_index=False).agg(changes=("sha", "nunique"))
    add_figure(
        figures,
        "Commit ranking",
        px.bar(ranking.sort_values("commits"), x="commits", y="contributor", orientation="h", color="active_days"),
    )
    add_figure(figures, "Contributor share of commits", px.pie(ranking, names="contributor", values="commits"))
    add_figure(
        figures, "Contributor activity over time", px.area(activity, x="month", y="commits", color="contributor")
    )
    add_figure(
        figures,
        "Contributor language specialization",
        px.bar(languages, x="contributor", y="changes", color="language", barmode="stack"),
    )
    by_type = commits_data.groupby("commit_type", as_index=False).agg(commits=("sha", "nunique"))
    by_hour = commit_timing(commits_data, TIMEZONE)
    monthly_repo = (
        commits_data.assign(month=period_strings(commits_data.author_date, "M"))
        .groupby(["month", "repo"], as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    merge_data = (
        commits_data.assign(category=commits_data.is_merge.astype(bool).map({True: "Merge", False: "Ordinary"}))
        .groupby("category", as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    add_figure(figures, "Conventional commit types", px.pie(by_type, names="commit_type", values="commits"))
    add_figure(
        figures,
        "Commit weekday-hour heatmap",
        commit_timing_figure(by_hour),
    )
    add_figure(
        figures,
        "Commit activity by repository",
        px.bar(monthly_repo, x="month", y="commits", color="repo", barmode="group", color_discrete_map=color),
    )
    add_figure(figures, "Commit file-change distribution", px.histogram(commits_data, x="files_changed", nbins=30))
    add_figure(figures, "Merge versus ordinary commits", px.bar(merge_data, x="category", y="commits"))
    by_language = loc_data.groupby(["repo", "language"], as_index=False).physical_loc.sum()
    churn = (
        commits_data[~commits_data.is_merge.astype(bool)]
        .groupby(["contributor", "repo"], as_index=False)
        .agg(additions=("additions", "sum"), deletions=("deletions", "sum"))
    )
    add_figure(
        figures,
        "Current physical LoC by language",
        px.bar(by_language, x="language", y="physical_loc", color="repo", barmode="group", color_discrete_map=color),
    )
    add_figure(
        figures,
        "Historical additions-deletions",
        px.bar(churn, x="contributor", y=["additions", "deletions"], barmode="group", facet_col="repo"),
    )
    add_figure(
        figures,
        "Tracked source-file size",
        px.treemap(loc_data, path=["repo", "directory", "path"], values="physical_loc", color="language"),
    )
    add_figure(
        figures,
        "Largest source directories",
        px.bar(
            loc_data.groupby(["repo", "directory"], as_index=False).physical_loc.sum().nlargest(25, "physical_loc"),
            x="physical_loc",
            y="directory",
            orientation="h",
        ),
    )
    comparison = pd.DataFrame(
        [
            {
                "repo": repo,
                **summary(
                    commits_data[commits_data.repo == repo],
                    files_data[files_data.repo == repo],
                    loc_data[loc_data.repo == repo],
                    TIMEZONE,
                ),
            }
            for repo in sorted(commits_data.repo.unique())
        ]
    )
    add_figure(
        figures,
        "Repository comparison",
        px.bar(
            comparison.melt(id_vars="repo", value_vars=["commits", "contributors", "loc", "churn"]),
            x="variable",
            y="value",
            color="repo",
            barmode="group",
            color_discrete_map=color,
        ),
    )
    add_figure(
        figures,
        "Repository activity",
        px.line(monthly_repo, x="month", y="commits", color="repo", color_discrete_map=color),
    )
    add_figure(
        figures, "Current language composition", px.sunburst(loc_data, path=["repo", "language"], values="physical_loc")
    )
    add_figure(
        figures,
        "Historical file-change activity by language",
        px.histogram(files_data, x="language", color="contributor", barmode="stack"),
    )
    hotspots = files_data.groupby(["repo", "path", "directory"], as_index=False).agg(
        commits=("sha", "nunique"), contributors=("contributor", "nunique")
    )
    module = files_data.groupby(["repo", "directory"], as_index=False).agg(
        changes=("sha", "nunique"), contributors=("contributor", "nunique")
    )
    add_figure(
        figures,
        "Most frequently changed files",
        px.bar(hotspots.nlargest(25, "commits"), x="commits", y="path", color="contributors", orientation="h"),
    )
    add_figure(
        figures,
        "Module activity hotspots",
        px.scatter(module, x="changes", y="contributors", size="changes", hover_name="directory"),
    )
    matrix = pd.crosstab(files_data.contributor, files_data.directory)
    if not matrix.empty:
        add_figure(
            figures,
            "Contributor versus directory activity",
            px.imshow(matrix, aspect="auto", color_continuous_scale="Viridis"),
        )
    monthly = (
        commits_data.assign(month=period_strings(commits_data.author_date, "M"))
        .groupby("month", as_index=False)
        .agg(commits=("sha", "nunique"), additions=("additions", "sum"), deletions=("deletions", "sum"))
    )
    monthly["cumulative_commits"] = monthly.commits.cumsum()
    add_figure(figures, "Cumulative commits", px.line(monthly, x="month", y="cumulative_commits"))
    add_figure(figures, "Monthly code churn", px.bar(monthly, x="month", y=["additions", "deletions"], barmode="group"))
    return figures


def build_assets_zip(commits_data: pd.DataFrame, files_data: pd.DataFrame, loc_data: pd.DataFrame) -> bytes:
    """Render the dashboard's local-data charts into a downloadable ZIP archive."""
    return figures_zip(all_figures(commits_data, files_data, loc_data), download_slug)


asset_scope = (
    active_tab,
    cache_version,
    tuple(selected_repos),
    tuple(selected_people),
    human_only,
    str(dates[0]),
    str(dates[1]),
    st.context.theme.type,
)
with st.sidebar:
    st.divider()
    st.caption("Core Git charts across the original local-data sections.")
    if st.button("Prepare core Git PNG assets (ZIP)", disabled=filtered.empty, width="stretch"):
        with st.spinner("Rendering high-resolution PNG assets…"):
            try:
                assets_zip = build_assets_zip(filtered, filtered_files, filtered_loc)
            except (RuntimeError, ValueError) as error:
                st.error(f"Core Git PNG export unavailable: {error}")
            else:
                st.session_state["assets_zip"] = assets_zip
                st.session_state["assets_scope"] = asset_scope
    if st.session_state.get("assets_scope") == asset_scope and "assets_zip" in st.session_state:
        st.download_button(
            "Download core Git PNG assets (ZIP)",
            st.session_state["assets_zip"],
            f"{download_slug}-assets.zip",
            "application/zip",
            width="stretch",
        )


def require_settings(feature: str, *keys: str) -> bool:
    """Show actionable, in-place instructions for disabled optional collectors."""
    missing = missing_settings(CONFIG, keys)
    if not missing:
        return True
    st.info(
        f"{feature} is disabled by configuration. Edit `{CONFIG_PATH.name}` "
        "(the active YAML settings file) and set these top-level keys:"
    )
    st.code(settings_yaml(missing), language="yaml")
    if "github_enabled" in keys or "github_deep_enabled" in keys:
        st.caption("GitHub analytics also require an authenticated GitHub CLI. Run `make gh-login` if needed.")
    st.caption("Save the file, run `make analyze` and reload the dashboard. Use `make export` to refresh reports.")
    return False


def render_github(kind: str) -> None:
    """Render tab-scoped GitHub events with explicit coverage and GitHub-specific author selection."""
    if not require_settings(
        "GitHub " + ("pull request" if kind == "pulls" else "issue") + " metrics", "github_enabled"
    ):
        return
    records, coverage = snapshot_data(metadata, selected_repos, kind, CONFIG["github_enabled"])
    available = sum(item["state"] == "available" for item in coverage)
    st.caption("Cached GitHub data from the latest analysis of each repository. Run `make analyze` to refresh.")
    st.dataframe(pd.DataFrame(coverage), hide_index=True, width="stretch")
    if not available:
        st.info(
            "GitHub collection is enabled but no repository data is available. Check the coverage reasons above; "
            "run `make check-gh`, `make gh-login` if needed, then `make analyze`."
        )
        return
    if available != len(coverage):
        st.warning(f"Partial coverage: {available}/{len(coverage)} repositories. Counts include available data only.")
    st.caption(
        "Date range filters event dates. Authors are the GitHub logins of creators, not closers or mergers. "
        "The Git contributor filter is not applied."
    )
    authors = sorted(records.author.unique(), key=str.casefold)
    selected_authors = st.multiselect("GitHub authors", authors, key=filter_key(f"github_authors_{kind}"))
    events = filter_events(records, kind, TIMEZONE, *dates, authors=selected_authors or None, humans_only=human_only)
    labels = ["Opened", "Closed"] if kind == "issues" else ["Opened", "Merged", "Closed"]
    cols = st.columns(len(labels))
    for col, label in zip(cols, labels, strict=True):
        display = "Closed without merge" if kind == "pulls" and label == "Closed" else label
        col.metric(display, int((events.event == label).sum()))
    st.caption("Closures reflect the latest closed_at timestamp; reopened history and review events are not collected.")
    if events.empty:
        st.info("No matching events in the selected date range and author filters.")
    else:
        daily = events.groupby(["date", "event"], as_index=False).size()
        chart(px.bar(daily, x="date", y="size", color="event", barmode="group"), f"{page} activity by day")
        per_author = events.groupby(["author", "event"], as_index=False).size()
        chart(px.bar(per_author, x="author", y="size", color="event", barmode="group"), f"{page} by GitHub author")
        per_repo = events.groupby(["repo", "event"], as_index=False).size()
        chart(px.bar(per_repo, x="repo", y="size", color="event", barmode="group"), f"{page} by repository")
    st.dataframe(events.sort_values("date", ascending=False), hide_index=True, width="stretch")
    st.download_button(
        "Download filtered GitHub events CSV",
        events.to_csv(index=False),
        f"{download_slug}-{kind}-events.csv",
        "text/csv",
    )
    st.download_button(
        "Download GitHub coverage CSV",
        pd.DataFrame(coverage).to_csv(index=False),
        f"{download_slug}-{kind}-coverage.csv",
        "text/csv",
    )
    scoped_records = records[~records.is_bot.astype(bool)] if human_only else records
    if selected_authors:
        scoped_records = scoped_records[scoped_records.author.isin(selected_authors)]
    st.subheader("Current state (all creation dates)")
    st.caption("Snapshot counts, independent of the selected date range; the latest state is not a historical state.")
    totals = snapshot_summary(scoped_records, coverage, kind)
    states = ["open", "closed"] if kind == "issues" else ["open", "merged", "closed"]
    for col, state in zip(st.columns(len(states)), states, strict=True):
        label = "Closed without merge" if kind == "pulls" and state == "closed" else state.title()
        col.metric(label, totals[state])


if not selected_repos and page not in {
    "Project Comparison",
    "Configuration / Data Sources",
    "Metric Definitions",
    "Export Reports",
}:
    st.warning("No repositories selected. Choose at least one repository to view analytics.")
    st.stop()


if filtered.empty and page not in {
    "Overview",
    "Contributors",
    "Pull Requests",
    "Issues",
    "Configuration / Data Sources",
    "Export Reports",
    "Churn & Rework",
    "Project Comparison",
    "Code Ownership",
    "Lines of Code",
    "Languages",
    "Files and Modules",
    "Repository Comparison",
    "Metric Definitions",
    "Collaboration",
    "CI / CD",
    "Code Quality",
    *DASHBOARDS,
}:
    st.warning("No commits match the selected filters. Adjust filters or run `make analyze` to refresh.")
    st.stop()


@st.cache_data(max_entries=24, show_spinner=False)
def cached_comparison(
    version: tuple,
    tabs: dict,
    start,
    end,
    humans: bool,
    timezone: str,
    rework_enabled: bool,
    github_enabled: bool,
    _frames: tuple,
):
    """Reuse a cross-project comparison with explicit independent scope and observation generation."""
    return compare_tabs(
        tabs, *_frames, start, end, humans, timezone, rework_enabled=rework_enabled, github_enabled=github_enabled
    )


@st.cache_data(max_entries=24, show_spinner=False)
def cached_project_overlap(version, tabs, start, end, humans, timezone, _frames):
    """Reuse independent cross-project scope and immutable dataset generation."""
    return project_overlap(tabs, *_frames, start, end, humans, timezone)


def render_contributor_profile() -> None:
    """Render a single identity's calendar and four-axis activity from the selected cached scope."""
    st.subheader("Contributor activity profile")
    history = filter_commits(
        commits, selected_repos, selected_people or None, humans_only=human_only, timezone=TIMEZONE
    )
    names = sorted(history.contributor.dropna().unique(), key=str.casefold)
    ctx = MetricContext(
        filtered, filtered_files, filtered_loc, metadata, selected_repos, CONFIG, *dates, human_only, history=history
    )
    sources = activity_sources(ctx)
    scope = fingerprint([active_tab, selected_repos, selected_people, human_only, names])
    # None is Streamlit's empty-selection value, not a stable selectable identity.
    github_only_option = "GitHub-only account (no linked Git author)"
    while github_only_option in names:
        github_only_option += " (mode)"
    selection = st.selectbox(
        "Contributor profile",
        [*names, github_only_option],
        key=filter_key(f"profile-person-{scope}"),
    )
    person = None if selection == github_only_option else selection
    configured = CONFIG.get("github_contributor_logins", {})
    defaults = sorted({login.casefold() for login in configured.get(person, noreply_logins(history, person))})
    if human_only:
        defaults = [login for login in defaults if not is_bot_login(login, CONFIG["bot_patterns"])]
    accounts = sorted(set(available_logins(sources)) | set(defaults))
    logins = st.multiselect(
        "Linked GitHub accounts",
        accounts,
        default=defaults,
        key=filter_key(f"profile-logins-{fingerprint([scope, person, accounts, defaults])}"),
        help="Confirm the login(s) belonging to this Git contributor. No name-based matching is performed.",
    )
    if person is not None and not logins:
        st.info("Select the contributor's GitHub account to include issues, pull requests and code reviews.")
    st.caption(
        "Account links come from settings, GitHub noreply email suggestions or your selection. "
        "Confirm suggested links; Git author names alone do not verify GitHub identity."
    )
    year = st.selectbox(
        "Activity year",
        list(range(dates[1].year, dates[0].year - 1, -1)),
        key=filter_key(f"profile-year-{fingerprint([scope, dates[0].year, dates[1].year])}"),
    )
    start, end = (
        max(dates[0], pd.Timestamp(year=year, month=1, day=1).date()),
        min(dates[1], pd.Timestamp(year=year, month=12, day=31).date()),
    )
    activity = contributor_activity(ctx, person, logins, sources, start, end)
    rows = list(activity.itertuples(index=False))
    for column, row in zip(st.columns(len(rows)), rows, strict=True):
        value = "N/A" if pd.isna(row.count) else f"{row.count:,}"
        if row.coverage == "partial" and pd.notna(row.count):
            value = "≥" + value
        column.metric(row.activity, value)
    profile_label = person or ", ".join(logins) or "Unlinked"
    if pd.notna(rows[0].count):
        selected = filter_commits(history, contributors=[person], start=start, end=end, timezone=TIMEZONE)
        daily = commit_daily(selected, TIMEZONE)
        chart(
            contribution_calendar(daily, year, start, end, theme=plotly_theme()),
            f"{year} authored commits — {profile_label}",
        )
    details, overview = st.columns([1, 2])
    with details:
        st.markdown("**Activity breakdown**")
        st.dataframe(activity, hide_index=True, width="stretch")
    with overview:
        if activity["count"].notna().any():
            chart(activity_overview_figure(activity, plotly_theme()), f"Activity overview — {profile_label}")
        else:
            st.info("No linked activity sources are available in the selected scope.")
    st.caption(
        "Percentages are shares of observed activity, not official GitHub contribution totals. "
        "Commits are distinct Git SHAs; issues and pull requests count creations, not closures. "
        "Code review counts distinct merged PRs reviewed before merge, excluding self-review, dated by merge. "
        "Open/unmerged PR reviews and individual review submission dates are not collected. "
        "N/A means missing/unlinked; * and ≥ indicate partial coverage."
    )
    profile_export = activity.assign(contributor=person, github_accounts=", ".join(logins), start=start, end=end)
    st.download_button(
        "Download contributor activity CSV",
        profile_export.to_csv(index=False),
        f"{download_slug}-contributor-activity-{year}.csv",
        key=filter_key(f"profile-csv-{scope}"),
    )


if page == "Overview":
    values = summary(filtered, filtered_files, filtered_loc, TIMEZONE)
    cards = [
        ("Unique commits", values["commits"]),
        ("Contributors", values["contributors"]),
        ("Current source LoC", values["loc"]),
        ("Ordinary-commit churn", values["churn"]),
        ("Files", values["files"]),
        ("Languages", values["languages"]),
        ("First commit", values["first_commit"]),
        ("Last commit", values["last_commit"]),
    ]
    for row in range(0, len(cards), 4):
        columns = st.columns(4)
        for column, (label, value) in zip(columns, cards[row : row + 4], strict=False):
            column.metric(label, f"{value:,}" if isinstance(value, int) else value)
    daily = commit_daily(filtered, TIMEZONE)
    chart(px.line(daily, x="date", y="commits", markers=True), "Commit activity by day")
    weekly = (
        filtered.assign(week=period_strings(filtered.author_date, "W"))
        .groupby("week", as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    chart(px.bar(weekly, x="week", y="commits"), "Commit activity by week")
    ranks = (
        filtered.groupby("contributor", as_index=False)
        .agg(commits=("sha", "nunique"), churn=("additions", "sum"))
        .sort_values("commits", ascending=False)
    )
    chart(
        px.bar(ranks, x="contributor", y="commits", color="churn", color_continuous_scale="Teal"),
        "Contributors by commits and additions",
    )
elif page == "Repository Activity":
    frequency = st.segmented_control("Aggregation", {"D": "Daily", "W": "Weekly", "M": "Monthly"}, default="W")
    activity = activity_by_period(filtered, TIMEZONE, frequency or "W")
    st.caption(f"Author timestamps are grouped in {TIMEZONE}. A commit is not a measure of time spent programming.")
    values = summary(filtered, filtered_files, filtered_loc, TIMEZONE)
    cards = [
        ("Active days", filtered.author_date.dt.tz_convert(TIMEZONE).dt.date.nunique()),
        ("Average active day", f"{values['average_daily_commits']:.2f}"),
        ("Latest commit", values["last_commit"]),
        ("Timezone", TIMEZONE),
    ]
    for column, (label, value) in zip(st.columns(4), cards, strict=True):
        column.metric(label, value)
    chart(px.line(activity, x="period", y="commits", markers=True), "Commit activity over time")
    chart(
        px.bar(activity, x="period", y=["additions", "deletions"], barmode="group"),
        "Historical additions and deletions",
    )
    timing = commit_timing(filtered, TIMEZONE)
    chart(
        commit_timing_figure(timing),
        "Commit timing by weekday and hour",
    )
elif page == "Contributor Insights":
    ranking = contributor_ranking(filtered).merge(
        filtered.groupby("contributor", as_index=False).agg(
            first=("author_date", "min"),
            last=("author_date", "max"),
            repositories=("repo", "nunique"),
        ),
        on="contributor",
        how="left",
    )
    chart(
        contributor_rank_bar(ranking, "repositories"),
        "Contributor commit distribution",
    )
    chart(
        px.pie(ranking, names="contributor", values="commits", custom_data=["commits", "share_percent"]),
        "Contributor share of commits",
    )
    monthly = (
        filtered.assign(month=period_strings(filtered.author_date, "M"))
        .groupby(["month", "contributor"], as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    chart(px.area(monthly, x="month", y="commits", color="contributor"), "Contributor activity over time")
    st.dataframe(ranking.sort_values("commits", ascending=False), width="stretch", hide_index=True)
elif page == "Churn & Rework":
    st.caption("Ordinary commit observations per repository; authored date; current physical LoC denominator.")
    if set(selected_repos) - {item["name"] for item in metadata if item.get("churn_schema") == 2}:
        st.warning("Refresh all repositories with make analyze to use exclusion-aware churn.")
        st.stop()
    if not selected_repos:
        st.info("Select repositories to analyze.")
        st.stop()
    normalized = churn_metrics(filtered, filtered_loc, dates[0], dates[1], TIMEZONE)
    st.dataframe(pd.DataFrame([normalized]), hide_index=True)
    repo_churn = churn_by_repository(filtered, filtered_loc, selected_repos, dates[0], dates[1], TIMEZONE)
    chart(px.bar(repo_churn, x="repo", y="churn_per_kloc"), "Churn per 1,000 current lines")
    st.dataframe(repo_churn, hide_index=True)
    st.download_button("Download normalized churn CSV", repo_churn.to_csv(index=False), "normalized_churn.csv")
    st.subheader("Repository churn concentration")
    ranked, concentration_stats = concentration(repo_churn)
    st.dataframe(pd.DataFrame([concentration_stats]), hide_index=True)
    if ranked.churn.sum():
        chart(px.pie(ranked, names="repo", values="churn"), "Repository churn shares")
        chart(px.line(ranked, x="repo", y="cumulative_share_pct", markers=True), "Churn Pareto cumulative share")
    st.dataframe(ranked[["repo", "churn", "churn_share_pct", "cumulative_share_pct"]], hide_index=True)
    st.download_button("Download churn concentration CSV", ranked.to_csv(index=False), "churn_concentration.csv")
    st.caption("HHI ranges from 1/n (equal shares) to 1 (one repository). Concentration is not a quality score.")
    st.subheader("Recent line rework")
    rework_on = require_settings("Recent line rework", "rework_enabled")
    events, cohorts, coverage = provenance_data(metadata if rework_on else [], selected_repos)
    window = 21
    if rework_on:
        st.caption(
            "Default-ref first-parent tree changes (including merges), committer dates; ignores author/bot "
            "filters. Exact text matching is not semantic rework."
        )
        st.dataframe(coverage, hide_index=True)
        if not coverage.state.eq("available").all():
            st.warning(
                "Some line provenance is unavailable. Check coverage reasons and run `make analyze`; "
                "shallow or unsupported histories may need to be resolved first."
            )
        window = st.selectbox("Rework window (days)", [7, 14, 21, 30, 90], index=2)
        recent = recent_rework(events, coverage, dates[0], dates[1], TIMEZONE, window)
        st.dataframe(recent, hide_index=True)
        if recent.recent_rework_pct.notna().any():
            chart(px.bar(recent, x="repo", y="recent_rework_pct"), "Recently introduced share of removed lines")
        else:
            st.info("No measurable recent rework rate in this period. Check coverage and removed-line counts.")
        st.download_button("Download recent rework CSV", recent.to_csv(index=False), "recent_rework.csv")
    st.subheader("Historical LoC and relative churn")
    if require_settings("Historical LoC and relative churn", "rework_enabled"):
        historical = historical_sizes(metadata, selected_repos, dates[0], dates[1], TIMEZONE)
        st.caption(
            "Historical first-parent text LoC and churn use the same provenance scope, not all-ref ordinary churn."
        )
        st.dataframe(historical, hide_index=True)
        if not historical.state.eq("available").all():
            st.info("Historical coverage is incomplete. Check line provenance coverage above and refresh analysis.")
        st.download_button("Download historical LoC CSV", historical.to_csv(index=False), "historical_loc.csv")
    st.subheader("Code survival and cohort rework")
    if require_settings("Code survival and cohort rework", "rework_enabled"):
        st.caption(
            "Only introductions with a complete observation window before the selected end and cache snapshot. "
            "Each horizon can have a different eligible population."
        )
        survival = survival_table(events, cohorts, coverage, dates[0], dates[1], TIMEZONE, HORIZONS)
        st.dataframe(survival, hide_index=True)
        if survival.survival_pct.notna().any():
            chart(px.line(survival, x="days", y="survival_pct", color="repo", markers=True), "Mature-cohort survival")
        else:
            st.info("No mature cohorts for the selected period. Check provenance coverage and extend the date range.")
        st.download_button("Download survival CSV", survival.to_csv(index=False), "code_survival.csv")
    st.subheader("Code half-life")
    if require_settings("Code half-life", "rework_enabled"):
        st.caption("Half-life uses a fixed mature population with 90-day follow-up.")
        halves = half_life(events, cohorts, coverage, dates[0], dates[1], TIMEZONE)
        st.dataframe(halves, hide_index=True)
        st.download_button("Download half-life CSV", halves.to_csv(index=False), "code_half_life.csv")
    st.subheader("File and module churn hotspots")
    level = st.radio("Hotspot level", ["path", "directory"], horizontal=True)
    hot = churn_hotspots(filtered_files, level)
    if not hot.empty:
        hot["label"] = hot.repo + ": " + hot[level]
        chart(px.bar(hot.head(25), x="churn", y="label", orientation="h", color="repo"), "Churn hotspots")
    st.dataframe(hot, hide_index=True)
    st.download_button("Download hotspots CSV", hot.to_csv(index=False), "churn_hotspots.csv")
    st.subheader("Recent rework hotspots")
    if require_settings("Recent rework hotspots", "rework_enabled"):
        st.caption("Recent rework hotspots use the independent first-parent removal-path scope.")
        recent_hot = rework_hotspots(events, dates[0], dates[1], TIMEZONE, window, level)
        if recent_hot.empty:
            st.info("No removal events in the selected period. Check line provenance coverage above.")
        st.dataframe(recent_hot, hide_index=True)
        st.download_button("Download rework hotspots CSV", recent_hot.to_csv(index=False), "rework_hotspots.csv")
    st.subheader("Churn by commit type")
    classified = churn_by_type(filtered)
    if not classified.empty:
        chart(
            px.bar(classified, x="commit_type", y=["additions", "deletions"], barmode="group"),
            "Churn by Conventional Commit type",
        )
    st.dataframe(classified, hide_index=True)
    st.download_button("Download commit-type churn CSV", classified.to_csv(index=False), "churn_by_type.csv")
    st.caption("Commit subjects are author-supplied labels, not verified classifications of engineering work.")
    st.subheader("Pull request and issue correlations")
    deep_on = require_settings(
        "PR details, reviews, bug-labelled issues and releases", "github_enabled", "github_deep_enabled"
    )
    correlation_on = require_settings(
        "PR size versus line rework", "github_enabled", "github_deep_enabled", "rework_enabled"
    )
    if deep_on:
        st.caption(
            "Optional GitHub enrichment; repository/date scope only. Exact merge SHA joins; correlation is not "
            "causation. Review events are not revision rounds."
        )
        prs, deep_coverage, bugs, releases = pr_correlations(
            metadata, selected_repos, events, cohorts, coverage, commits, dates[0], dates[1], TIMEZONE, window
        )
        st.dataframe(deep_coverage, hide_index=True)
        if not deep_coverage.state.eq("available").all():
            st.warning(
                "GitHub enrichment coverage is incomplete. Check GitHub CLI authentication, repository access "
                "and API limits, then run `make analyze`."
            )
        if correlation_on:
            correlations = [{"scope": "Selected repositories", **spearman_size_rework(prs)}]
            correlations.extend({"scope": repo, **spearman_size_rework(group)} for repo, group in prs.groupby("repo"))
            st.dataframe(pd.DataFrame(correlations), hide_index=True)
            if not prs.dropna(subset=["pr_churn", "rework_pct"]).empty:
                chart(
                    px.scatter(prs, x="pr_churn", y="rework_pct", color="repo", hover_data=["number"]),
                    "PR size versus mature-cohort rework",
                )
            else:
                st.info(
                    "No matched mature PR cohorts. Check provenance coverage, exact merge SHAs and follow-up dates."
                )
            st.download_button("Download PR correlation CSV", prs.to_csv(index=False), "pr_correlation.csv")
        visible_prs = prs if correlation_on else prs.drop(columns=["introduced_lines", "rework_pct"])
        st.dataframe(visible_prs, hide_index=True)
        st.dataframe(bugs, hide_index=True)
        st.dataframe(releases, hide_index=True)
        for label, frame in [
            ("PR details", visible_prs),
            ("GitHub enrichment coverage", deep_coverage),
            ("Bug-labelled issues", bugs),
            ("Post-release fix commits", releases),
        ]:
            st.download_button("Download " + label + " CSV", frame.to_csv(index=False), label.lower() + ".csv")
elif page == "Code Evolution":
    st.caption("Historical churn is Git numstat activity, not a historical source-code size estimate.")
    monthly = activity_by_period(filtered, TIMEZONE, "M")
    chart(
        px.bar(monthly, x="period", y=["additions", "deletions", "net_changes"], barmode="group"),
        "Monthly code changes",
    )
    churn_by_repo = (
        filtered[~filtered.is_merge.astype(bool)]
        .groupby("repo", as_index=False)
        .agg(additions=("additions", "sum"), deletions=("deletions", "sum"), churn=("additions", "sum"))
    )
    churn_by_repo["churn"] = churn_by_repo.additions + churn_by_repo.deletions
    chart(
        px.bar(churn_by_repo, x="repo", y="churn", color="repo", color_discrete_map=color),
        "Historical churn by repository",
    )
    hotspots = filtered_files.groupby(["repo", "path", "directory"], as_index=False).agg(
        commits=("sha", "nunique"), contributors=("contributor", "nunique")
    )
    chart(
        px.bar(hotspots.nlargest(25, "commits"), x="commits", y="path", color="contributors", orientation="h"),
        "Most frequently changed files",
    )
elif page == "Commit Patterns":
    conventional = (
        filtered.assign(category=filtered.commit_type.ne("nonconventional").map({True: "Conventional", False: "Other"}))
        .groupby("category", as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    chart(px.pie(conventional, names="category", values="commits"), "Conventional Commit adoption")
    types = filtered.groupby(["repo", "commit_type"], as_index=False).agg(commits=("sha", "nunique"))
    chart(
        px.bar(types, x="commit_type", y="commits", color="repo", barmode="group", color_discrete_map=color),
        "Commit type distribution by repository",
    )
    scopes = (
        filtered[filtered.scope.astype(bool)]
        .groupby("scope", as_index=False)
        .agg(commits=("sha", "nunique"))
        .nlargest(20, "commits")
    )
    if not scopes.empty:
        chart(px.bar(scopes, x="commits", y="scope", orientation="h"), "Most common Conventional Commit scopes")
    intervals = commit_intervals(filtered)
    if not intervals.empty:
        st.metric("Median interval between authored commits", f"{intervals.median():.1f} hours")
        chart(
            px.histogram(intervals, nbins=30, labels={"value": "Hours between commits"}), "Commit interval distribution"
        )
elif page == "Contributions Calendar":
    st.caption("Not GitHub official contribution counting. Counts selected local Git authored commits.")
    calendar_years = localized_timestamps(filtered, TIMEZONE).dt.year
    year = st.selectbox("Year", sorted(calendar_years.unique(), reverse=True))
    daily = commit_daily(filtered[calendar_years == year], TIMEZONE)
    chart(
        contribution_calendar(daily, int(year), *dates, theme=plotly_theme()),
        f"{year} authored commits per day",
    )
    stats = contribution_streaks(daily, year, TIMEZONE)
    cards = (
        ("Authored commits", f"{daily.commits.sum():,}"),
        ("Active days", stats["active_days"]),
        ("Longest streak", f"{stats['longest_streak']} days"),
        ("Current streak", f"{stats['current_streak']} days"),
        ("Average per active day", f"{stats['average_active_day']:.2f}"),
    )
    for column, (label, value) in zip(st.columns(len(cards)), cards, strict=True):
        column.metric(label, value)
    st.caption(f"Most active day: {stats['most_active_day'] or 'Unavailable'} · Timezone: {TIMEZONE}")
elif page == "Contributors":
    render_contributor_profile()
    if filtered.empty:
        st.info("No authored commits match the selected filters for contributor comparison.")
    else:
        ranking = contributor_ranking(filtered).merge(
            filtered.groupby("contributor", as_index=False).agg(
                additions=("additions", "sum"),
                deletions=("deletions", "sum"),
                files=("files_changed", "sum"),
                active_days=("author_date", lambda x: active_day_count(x, TIMEZONE)),
            ),
            on="contributor",
            how="left",
        )
        chart(
            contributor_rank_bar(ranking, "active_days"),
            "Commit ranking",
        )
        chart(
            px.pie(ranking, names="contributor", values="commits", custom_data=["commits", "share_percent"]),
            "Contributor share of commits",
        )
        activity = (
            filtered.assign(month=period_strings(filtered.author_date, "M"))
            .groupby(["month", "contributor"], as_index=False)
            .agg(commits=("sha", "nunique"))
        )
        chart(px.area(activity, x="month", y="commits", color="contributor"), "Contributor activity over time")
        languages = filtered_files.groupby(["contributor", "language"], as_index=False).agg(changes=("sha", "nunique"))
        chart(
            px.bar(languages, x="contributor", y="changes", color="language", barmode="stack"),
            "Contributor language specialization",
        )
        st.dataframe(ranking.sort_values("commits", ascending=False), width="stretch", hide_index=True)
elif page == "Git Commits":
    by_type = filtered.groupby("commit_type", as_index=False).agg(commits=("sha", "nunique"))
    by_hour = commit_timing(filtered, TIMEZONE)
    chart(px.pie(by_type, names="commit_type", values="commits"), "Conventional commit types")
    chart(
        commit_timing_figure(by_hour),
        "Commit weekday/hour heatmap",
    )
    monthly = (
        filtered.assign(month=period_strings(filtered.author_date, "M"))
        .groupby(["month", "repo"], as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    chart(
        px.bar(monthly, x="month", y="commits", color="repo", barmode="group", color_discrete_map=color),
        "Commit activity by repository",
    )
    chart(px.histogram(filtered, x="files_changed", nbins=30), "Commit file-change distribution")
    merge_data = (
        filtered.assign(category=filtered.is_merge.astype(bool).map({True: "Merge", False: "Ordinary"}))
        .groupby("category", as_index=False)
        .agg(commits=("sha", "nunique"))
    )
    chart(px.bar(merge_data, x="category", y="commits"), "Merge versus ordinary commits")
elif page == "Lines of Code":
    st.caption(
        "Current LoC derives from tracked working-tree files. Churn derives from non-merge Git numstat; "
        "they are different measures."
    )
    by_language = filtered_loc.groupby(["repo", "language"], as_index=False).physical_loc.sum()
    chart(
        px.bar(by_language, x="language", y="physical_loc", color="repo", barmode="group", color_discrete_map=color),
        "Current physical LoC by language",
    )
    churn = (
        filtered[~filtered.is_merge.astype(bool)]
        .groupby(["contributor", "repo"], as_index=False)
        .agg(additions=("additions", "sum"), deletions=("deletions", "sum"))
    )
    chart(
        px.bar(churn, x="contributor", y=["additions", "deletions"], barmode="group", facet_col="repo"),
        "Historical additions/deletions",
    )
    chart(
        px.treemap(filtered_loc, path=["repo", "directory", "path"], values="physical_loc", color="language"),
        "Tracked source-file size",
    )
    chart(
        px.bar(
            filtered_loc.groupby(["repo", "directory"], as_index=False).physical_loc.sum().nlargest(25, "physical_loc"),
            x="physical_loc",
            y="directory",
            orientation="h",
        ),
        "Largest source directories",
    )
elif page == "Code Ownership":
    st.caption("Surviving-line attribution on the committed default ref is not architectural ownership.")
elif page in {"Pull Requests", "Issues"}:
    render_github("pulls" if page == "Pull Requests" else "issues")
    st.caption("For advanced PR review, bug-label, release and rework metrics, see Churn & Rework.")
elif page == "Project Comparison":
    st.caption("All repositories in chosen tabs; independent common dates and bot policy. Sidebar scope is ignored.")
    require_settings("Cross-project rework and survival", "rework_enabled")
    require_settings("Cross-project GitHub issue and PR activity", "github_enabled")
    chosen = st.multiselect("Project tabs", list(TABS), default=list(TABS), key="comparison_tabs")
    today = pd.Timestamp.now(tz=TIMEZONE).date()
    common = st.date_input("Common comparison period", (today - pd.Timedelta(days=29), today), key="comparison_dates")
    humans = st.checkbox("Exclude bots in all projects", value=True, key="comparison_humans")
    if len(common) != 2 or not chosen:
        st.stop()
    compared = cached_comparison(
        cache_version,
        {name: TABS[name] for name in chosen},
        common[0],
        common[1],
        humans,
        TIMEZONE,
        CONFIG["rework_enabled"],
        CONFIG["github_enabled"],
        (all_commits, all_loc, all_metadata),
    )
    st.dataframe(compared, hide_index=True)
    for flag, column, label in [
        ("rework_enabled", "provenance_covered", "Line provenance"),
        ("github_enabled", "issues_covered", "GitHub issues"),
        ("github_enabled", "pulls_covered", "GitHub pull requests"),
    ]:
        if CONFIG[flag] and (column not in compared or not compared[column].eq(compared.repositories).all()):
            st.info(
                f"{label} coverage is incomplete for some projects. Check Configuration / Data Sources "
                "and run `make analyze` after resolving collection issues."
            )
    st.caption(
        "21-day rework/survival use first-parent history and ignore the bot policy; GitHub uses original author."
    )
    options = [
        key
        for key in [
            "churn_per_kloc",
            "churn_per_day",
            "churn",
            "hhi",
            "largest_share_pct",
            "unique_commits",
            "contributors",
            "recent_rework_pct",
            "cohort_survival_pct",
            "issues_opened",
            "issues_closed",
            "pulls_opened",
            "pulls_merged",
            "pulls_closed",
        ]
        if key in compared and compared[key].notna().any()
    ]
    if options:
        metric = st.selectbox("Comparison metric", options)
        chart(px.bar(compared, x="tab", y=metric), "Project comparison — " + metric)
    st.download_button("Download project comparison CSV", compared.to_csv(index=False), "project_comparison.csv")
    st.subheader("Cross-project contributor overlap")
    st.caption("Exact normalized Git contributor identities; Jaccard = shared / union. Incomplete histories are null.")
    overlap = cached_project_overlap(
        cache_version,
        {name: TABS[name] for name in chosen},
        common[0],
        common[1],
        humans,
        TIMEZONE,
        (all_commits, all_metadata),
    )
    st.dataframe(overlap, hide_index=True)
    st.download_button("Download contributor overlap CSV", overlap.to_csv(index=False), "project_overlap.csv")
elif page == "Repository Comparison":
    comparison = repository_comparison(filtered, filtered_loc, TIMEZONE)
    if comparison.empty:
        st.info("No current tracked files or matching commits to compare.")
    else:
        chart(
            px.bar(
                comparison.melt(id_vars="repo", value_vars=["commits", "contributors", "loc", "churn"]),
                x="variable",
                y="value",
                color="repo",
                barmode="group",
                color_discrete_map=color,
            ),
            "Repository comparison",
        )
        chart(
            px.line(
                filtered.assign(month=period_strings(filtered.author_date, "M"))
                .groupby(["month", "repo"], as_index=False)
                .agg(commits=("sha", "nunique")),
                x="month",
                y="commits",
                color="repo",
                color_discrete_map=color,
            ),
            "Repository activity",
        )
        st.dataframe(comparison, width="stretch", hide_index=True)
elif page == "Languages":
    chart(px.sunburst(filtered_loc, path=["repo", "language"], values="physical_loc"), "Current language composition")
    chart(
        px.histogram(filtered_files, x="language", color="contributor", barmode="stack"),
        "Historical file-change activity by language",
    )
elif page == "Files and Modules":
    hotspots = filtered_files.groupby(["repo", "path", "directory"], as_index=False).agg(
        commits=("sha", "nunique"), contributors=("contributor", "nunique")
    )
    chart(
        px.bar(hotspots.nlargest(25, "commits"), x="commits", y="path", color="contributors", orientation="h"),
        "Most frequently changed files",
    )
    module = filtered_files.groupby(["repo", "directory"], as_index=False).agg(
        changes=("sha", "nunique"), contributors=("contributor", "nunique")
    )
    chart(
        px.scatter(module, x="changes", y="contributors", size="changes", hover_name="directory"),
        "Module activity hotspots",
    )
elif page == "Collaboration":
    matrix = pd.crosstab(filtered_files.contributor, filtered_files.directory)
    if not matrix.empty:
        chart(
            px.imshow(matrix, aspect="auto", color_continuous_scale="Viridis"), "Contributor versus directory activity"
        )
    st.caption("Shared files and review interactions describe collaboration, not productivity.")
elif page == "Historical Trends":
    monthly = (
        filtered.assign(month=period_strings(filtered.author_date, "M"))
        .groupby("month", as_index=False)
        .agg(commits=("sha", "nunique"), additions=("additions", "sum"), deletions=("deletions", "sum"))
    )
    monthly["cumulative_commits"] = monthly.commits.cumsum()
    chart(px.line(monthly, x="month", y="cumulative_commits"), "Cumulative commits")
    chart(px.bar(monthly, x="month", y=["additions", "deletions"], barmode="group"), "Monthly code churn")
elif page == "Data Explorer":
    st.dataframe(filtered.sort_values("author_date", ascending=False), width="stretch", hide_index=True)
    st.download_button(
        "Download filtered commits CSV",
        filtered.to_csv(index=False),
        f"{download_slug}-filtered_commits.csv" if "tabs" in CONFIG else "filtered_commits.csv",
        "text/csv",
    )
elif page == "Code Quality":
    st.caption("Python AST analysis of committed default-ref files. Other languages are not analyzed.")
elif page == "CI / CD":
    st.caption("Latest retained run attempts; elapsed-time metrics are proxies, not job execution minutes.")
elif page == "Metric Definitions":
    st.dataframe(definitions(), hide_index=True, width="stretch")
    st.caption("Coverage describes collected data, not developer performance. Review source coverage below.")
    st.dataframe(
        history_coverage(
            MetricContext(filtered, filtered_files, filtered_loc, metadata, selected_repos, CONFIG, *dates)
        ),
        hide_index=True,
    )
    st.dataframe(pd.DataFrame(feature_status(CONFIG)), hide_index=True)
elif page == "Export Reports":
    require_settings("Rework, historical LoC, survival and hotspot exports", "rework_enabled")
    require_settings("GitHub issue and PR exports", "github_enabled")
    require_settings("PR details, reviews, bugs and releases exports", "github_enabled", "github_deep_enabled")
    require_settings("PR rework correlation exports", "github_enabled", "github_deep_enabled", "rework_enabled")
    for spec in SPECS:
        if spec.requires:
            require_settings(spec.title + " export", *spec.requires)
    st.caption("Reports are files from the last export; regenerate them after changing settings.")
    st.write("Use `python main.py export --all` to regenerate CSV, JSON, and executive HTML reports.")
    report_paths = [
        path
        for kind in ("csv", "json", "reports", "charts")
        for path in (export_dir / kind).rglob("*")
        if path.is_file()
    ]
    st.dataframe(
        pd.DataFrame({"path": [str(p.relative_to(ROOT)) for p in sorted(report_paths)]}),
        hide_index=True,
    )
elif page == "Configuration / Data Sources":
    if CONFIG["performance_history_enabled"]:
        st.subheader("Local performance history")
        recent = recent_performance(ROOT, 100)
        if recent:
            st.dataframe(pd.DataFrame(recent), hide_index=True)
        else:
            st.info("No performance observations collected yet. Run `make`.")
    st.subheader("Optional metric configuration")
    st.caption(f"Active settings file: `{CONFIG_PATH.name}`. Enabled means configured, not necessarily collected.")
    st.dataframe(pd.DataFrame(feature_status(CONFIG)), hide_index=True)
    require_settings("GitHub issue and PR metrics", "github_enabled")
    require_settings("Line provenance metrics", "rework_enabled")
    require_settings("GitHub enrichment", "github_enabled", "github_deep_enabled")
    if CONFIG["rework_enabled"]:
        st.subheader("Line provenance coverage")
        st.dataframe(provenance_data(metadata, selected_repos)[2], hide_index=True)
    st.json(
        {
            "repositories": public_metadata(metadata),
            "github": {
                kind: snapshot_data(metadata, selected_repos, kind, CONFIG["github_enabled"])[1] for kind in KINDS
            },
            "scope": f"Git scope {CONFIG['history_scope']}, unique SHAs, ordinary-commit numstat churn; "
            "current LoC from Git-tracked files.",
        }
    )


elif page in DASHBOARDS:
    st.caption(DASHBOARDS[page].description)


@st.cache_data(max_entries=96, show_spinner=False)
def cached_research(key: str, scope: tuple, _ctx: MetricContext):
    """Cache one research table under its immutable dataset, settings and exact filter scope."""
    spec = next(spec for spec in SPECS if spec.key == key)
    return table_state(_ctx, spec)


def render_research_metrics() -> None:
    """Render shared research tables at the associated dashboard location."""
    ctx = MetricContext(
        filtered,
        filtered_files,
        filtered_loc,
        metadata,
        selected_repos,
        CONFIG,
        dates[0],
        dates[1],
        human_only,
        history=commits,
    )
    dashboard = DASHBOARDS.get(page)
    if dashboard:
        specs = {spec.key: spec for spec in SPECS}
        selected_specs = [specs[key] for key in dashboard.metrics]
    else:
        selected_specs = [spec for spec in SPECS if spec.page == page]
    for spec in selected_specs:
        st.subheader(spec.title)
        st.caption(f"{spec.definition} Scope: {spec.scope}.")
        if not require_settings(spec.title, *spec.requires):
            continue
        table, coverage, state = cached_research(spec.key, (*filter_scope, fingerprint(CONFIG)), ctx)
        if not coverage.empty:
            st.dataframe(coverage, hide_index=True)
        if state in {"unavailable", "partial"}:
            st.warning("Collection coverage is incomplete. Check repository status and run `make analyze`.")
        if table.empty:
            st.info("No observations available for the selected scope.")
            continue
        if spec.key == "review_network":
            top = table.nlargest(50, "reviewed_prs")
            chart(
                px.bar(top, x="reviewed_prs", y="reviewer", color="pr_author", facet_col="repo", orientation="h"),
                spec.title,
            )
        elif spec.key == "shared_file_collaboration":
            top = table.nlargest(50, "shared_files")
            chart(
                px.bar(
                    top, x="shared_files", y="contributor_a", color="contributor_b", facet_col="repo", orientation="h"
                ),
                spec.title,
            )
        special_figure = research_figure(spec.key, table)
        if special_figure is not None:
            chart(special_figure, spec.title)
        elif spec.chart and all(col in table for col in spec.chart):
            x, y = spec.chart
            if spec.key == "kaplan_meier":
                chart(
                    px.line(
                        table, x=x, y=y, color="repo", line_shape="hv", hover_data=["at_risk", "removed", "censored"]
                    ),
                    spec.title,
                )
            elif spec.key == "churn_anomalies":
                chart(
                    px.line(table, x=x, y=y, color="repo", markers=True, hover_data=["robust_z", "anomaly"]), spec.title
                )
            else:
                chart(px.bar(table.head(50), x=x, y=y, color="repo" if "repo" in table else None), spec.title)
        st.dataframe(table, hide_index=True, width="stretch")
        st.download_button(
            f"Download {spec.title} CSV", table.to_csv(index=False), f"{spec.key}.csv", key=f"research-{spec.key}"
        )


render_research_metrics()


with st.sidebar:
    if section_figures:
        # Include the active page and exact styled figure content (including page-specific controls).
        section_signature = (active_tab, page, figure_bundle_signature(section_figure_digests))
        if st.button("Prepare current section PNG assets (ZIP)", key="prepare-section-assets"):
            with st.spinner("Rendering current section PNG assets…"):
                try:
                    section_zip = figures_zip(section_figures, download_slug)
                except (RuntimeError, ValueError) as error:
                    st.error(f"Section PNG export unavailable: {error}")
                else:
                    st.session_state["section_assets"] = (section_signature, section_zip)
        previous_section_assets = st.session_state.get("section_assets")
        if previous_section_assets and previous_section_assets[0] == section_signature:
            section_slug = re.sub(r"[^a-z0-9]+", "-", page.lower()).strip("-")
            st.download_button(
                "Download current section PNG assets (ZIP)",
                previous_section_assets[1],
                f"{download_slug}-{section_slug}-assets.zip",
                "application/zip",
                key="download-section-assets",
            )


# Log the first successful Streamlit script completion separately from HTTP server readiness.
# This measures server-side construction of the UI, not the browser's paint time.
if not st.session_state.get("startup_timing_reported"):
    try:
        elapsed = perf_counter() - float(os.environ.get("CONTRIBUTION_ANALYTICS_STARTED", "nan"))
        if math.isfinite(elapsed) and elapsed >= 0:
            print(f"[Startup] First dashboard page script completed in {elapsed:.1f}s from command start", flush=True)
            if CONFIG["performance_history_enabled"] and os.environ.get("CONTRIBUTION_ANALYTICS_RUN_ID"):
                PerformanceRun(ROOT).record("startup", "first dashboard script", elapsed, once=True)
    except ValueError:
        pass
    st.session_state["startup_timing_reported"] = True
