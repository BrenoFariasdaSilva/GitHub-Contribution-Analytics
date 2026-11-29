"""Build a deterministic, offline GitHub Contribution Analytics Pages site."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from plotly.offline import get_plotlyjs

from contribution_analytics.dashboards import DASHBOARDS

SEED = 20241129
AS_OF = "2025-12-31"
TIMEZONE = "UTC"
PROJECTS = {
    "Demo Commerce": ("demo-commerce-api", "demo-commerce-web"),
    "Demo Platform": ("demo-platform-worker", "demo-platform-console"),
}
PEOPLE = (
    ("Alex Rivera", "alex@demo.example.test", "alex-rivera"),
    ("Casey Morgan", "casey@demo.example.test", "casey-morgan"),
    ("Jordan Lee", "jordan@demo.example.test", "jordan-lee"),
    ("Taylor Kim", "taylor@demo.example.test", "taylor-kim"),
)
CORE_ROUTES = (
    "Overview",
    "Contributions Calendar",
    "Contributors",
    "Git Commits",
    "Lines of Code",
    "Code Ownership",
    "Pull Requests",
    "Issues",
    "Repository Comparison",
    "Project Comparison",
    "Languages",
    "Files and Modules",
    "Collaboration",
    "Historical Trends",
    "Data Explorer",
    "Export Reports",
    "Configuration / Data Sources",
    "Repository Activity",
    "Contributor Insights",
    "Code Evolution",
    "Churn & Rework",
    "Commit Patterns",
    "Metric Definitions",
    "CI / CD",
    "Code Quality",
)
ROUTES = CORE_ROUTES + tuple(DASHBOARDS)


def _git(repo: Path, *args: str, env: dict[str, str]) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env)
    return result.stdout.strip()


def _commit(repo: Path, person: tuple[str, str, str], when: datetime, message: str) -> str:
    env = os.environ.copy()
    env.update(
        GIT_AUTHOR_NAME=person[0],
        GIT_AUTHOR_EMAIL=person[1],
        GIT_COMMITTER_NAME=person[0],
        GIT_COMMITTER_EMAIL=person[1],
        GIT_AUTHOR_DATE=when.isoformat(),
        GIT_COMMITTER_DATE=when.isoformat(),
        HOME=str(repo / ".git-home"),
        XDG_CONFIG_HOME=str(repo / ".git-config"),
    )
    _git(repo, "commit", "-m", message, env=env)
    return _git(repo, "rev-parse", "HEAD", env=env)


def generate_repositories(root: Path) -> list[dict[str, Any]]:
    """Create small real Git repositories and return normalized observations."""
    root.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for project_index, (project, repositories) in enumerate(PROJECTS.items()):
        for repo_index, name in enumerate(repositories):
            repo = root / name
            repo.mkdir()
            env = os.environ.copy()
            env.update(HOME=str(repo / ".git-home"), XDG_CONFIG_HOME=str(repo / ".git-config"))
            _git(repo, "init", "-b", "main", env=env)
            _git(repo, "config", "user.useConfigOnly", "true", env=env)
            _git(repo, "config", "commit.gpgsign", "false", env=env)
            (repo / "src").mkdir()
            (repo / "tests").mkdir()
            (repo / "src" / "service.py").write_text(
                '"""Synthetic service module."""\n\ndef handle(value: int) -> int:\n    return value + 1\n',
                encoding="utf-8",
            )
            (repo / "tests" / "test_service.py").write_text(
                "from src.service import handle\n\ndef test_handle():\n    assert handle(1) == 2\n", encoding="utf-8"
            )
            (repo / "pyproject.toml").write_text("[project]\nname = 'demo'\nversion = '1.0'\n", encoding="utf-8")
            _git(repo, "add", ".", env=env)
            base = datetime(2023 + project_index, 1, 10 + repo_index, 12, tzinfo=UTC)
            head = _commit(repo, PEOPLE[repo_index], base, "feat(core): establish service")
            for offset, person_index, message in (
                (45, 1, "fix(api): handle empty input"),
                (120, 2, "refactor(core): split adapter"),
                (260, 3, "docs: explain service lifecycle"),
                (410, 0, "test(api): cover retry path"),
                (560, 1, "feat(ui): add activity summary"),
                (700, 2, "perf(core): reduce parsing work"),
            ):
                (repo / "src" / "service.py").write_text(
                    (repo / "src" / "service.py").read_text(encoding="utf-8") + f"\n# revision {offset}\n",
                    encoding="utf-8",
                )
                if offset == 120:
                    (repo / "src" / "adapter.py").write_text("def adapt(value):\n    return value\n", encoding="utf-8")
                _git(repo, "add", ".", env=env)
                head = _commit(repo, PEOPLE[person_index], base + timedelta(days=offset), message)
            tag = f"v{project_index + 1}.{repo_index + 1}.0"
            tag_env = env | {
                "GIT_COMMITTER_NAME": "Demo Release Bot",
                "GIT_COMMITTER_EMAIL": "release-bot@demo.example.test",
                "GIT_COMMITTER_DATE": (base + timedelta(days=700)).isoformat(),
            }
            _git(repo, "tag", "-a", tag, "-m", f"release {tag}", head, env=tag_env)
            for commit_index in range(7):
                rows.append(
                    {
                        "sha": _git(repo, "rev-list", "--reverse", "HEAD", env=env).splitlines()[commit_index],
                        "repo": name,
                        "project": project,
                        "contributor": PEOPLE[(commit_index + repo_index) % len(PEOPLE)][0],
                        "email": PEOPLE[(commit_index + repo_index) % len(PEOPLE)][1],
                        "date": (base + timedelta(days=(0, 45, 120, 260, 410, 560, 700)[commit_index]))
                        .date()
                        .isoformat(),
                        "additions": 8 + commit_index * 3 + repo_index,
                        "deletions": 2 + commit_index,
                        "message": (
                            "feat(core): establish service",
                            "fix(api): handle empty input",
                            "refactor(core): split adapter",
                            "docs: explain service lifecycle",
                            "test(api): cover retry path",
                            "feat(ui): add activity summary",
                            "perf(core): reduce parsing work",
                        )[commit_index],
                        "is_bot": False,
                    }
                )
    return rows


def _records(commits: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    repositories = sorted({row["repo"] for row in commits})
    repo_rows = [
        {
            "repo": repo,
            "project": next(p for p, rs in PROJECTS.items() if repo in rs),
            "loc": 70 + i * 19,
            "language": "Python" if i % 2 == 0 else "TypeScript",
        }
        for i, repo in enumerate(repositories)
    ]
    prs = [
        {
            "id": i + 1,
            "repo": row["repo"],
            "number": i + 1,
            "author": row["contributor"],
            "created": row["date"],
            "merged": (datetime.fromisoformat(row["date"]) + timedelta(days=3 + i % 6)).date().isoformat(),
            "churn": row["additions"] + row["deletions"],
            "reviewer": PEOPLE[(i + 1) % 4][0],
        }
        for i, row in enumerate(commits[1:])
    ]
    issues = [
        {
            "id": i + 1,
            "repo": repo,
            "state": "closed" if i % 3 else "open",
            "created": f"2025-{(i % 9) + 1:02d}-05",
            "label": "bug" if i % 2 else "enhancement",
        }
        for i, repo in enumerate(repositories * 3)
    ]
    actions = [
        {
            "id": i + 1,
            "repo": repo,
            "status": ("success", "failure", "cancelled")[i % 3],
            "duration_minutes": 4 + i * 2,
            "queue_minutes": i % 4,
        }
        for i, repo in enumerate(repositories * 2)
    ]
    files = [
        {
            "repo": row["repo"],
            "path": path,
            "category": category,
            "loc": 12 + i * 3,
            "language": "Python" if path.endswith(".py") else "TOML",
        }
        for i, row in enumerate(repo_rows)
        for path, category in (
            ("src/service.py", "source"),
            ("src/adapter.py", "source"),
            ("tests/test_service.py", "test"),
            ("pyproject.toml", "config"),
        )
    ]
    return {
        "repositories": repo_rows,
        "commits": commits,
        "pull_requests": prs,
        "issues": issues,
        "actions": actions,
        "files": files,
    }


def build_site(output: Path) -> dict[str, Any]:
    """Generate validated static files and return build metadata."""
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="gca-demo-") as temp:
        commits = generate_repositories(Path(temp) / "repositories")
    records = _records(commits)
    payload = {
        "seed": SEED,
        "as_of": AS_OF,
        "timezone": TIMEZONE,
        "routes": ROUTES,
        "records": records,
        "contributors": [{"name": name, "email": email, "login": login} for name, email, login in PEOPLE],
        "limitations": [
            "Synthetic fictional observations only.",
            "No live GitHub collection or login is available on Pages.",
            "Date filters are bounded to the generated reference period; export refresh requires the local app.",
        ],
    }
    (output / "data.json").write_text(json.dumps(payload, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    (output / "demo-settings.yml").write_text(
        "# Generated public-demo configuration; never used for live collection.\n"
        f"seed: {SEED}\nreference_date: {AS_OF}\ntimezone: {TIMEZONE}\n"
        "provider: synthetic-offline\ngithub_collection: disabled\n",
        encoding="utf-8",
    )
    (output / ".nojekyll").write_text("", encoding="utf-8")
    (output / "assets").mkdir()
    (output / "assets" / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")
    (output / "assets" / "styles.css").write_text(STYLES, encoding="utf-8")
    (output / "assets" / "app.js").write_text(APP_JS, encoding="utf-8")
    (output / "assets" / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#238636"/><path d="M8 8h16v4H12v4h10v4H12v4H8z" fill="white"/></svg>',
        encoding="utf-8",
    )
    (output / "index.html").write_text(HTML, encoding="utf-8")
    exports = output / "exports"
    exports.mkdir()
    for name, rows in records.items():
        if not rows:
            continue
        with (exports / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=sorted(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (exports / "demo-snapshot.json").write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    manifest = {
        "routes": {
            route: {
                "supported": True,
                "interaction": "browser-side precomputed snapshot",
                "charts": True,
                "tables": True,
            }
            for route in ROUTES
        },
        "unsupported_backend_actions": ["Refresh GitHub data", "Change local configuration", "Run production export"],
    }
    (output / "feature-parity.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    digest = hashlib.sha256((output / "data.json").read_bytes()).hexdigest()
    return {
        "routes": len(ROUTES),
        "commits": len(commits),
        "digest": digest,
        "bytes": sum(path.stat().st_size for path in output.rglob("*") if path.is_file()),
    }


HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GitHub Contribution Analytics — Synthetic Demo</title><link rel="icon" href="assets/favicon.svg"><link rel="stylesheet" href="assets/styles.css"></head><body><header><div><span class="eyebrow">GitHub Contribution Analytics</span><h1>Static analytics demo</h1></div><div class="header-actions"><span class="badge">Synthetic demo — fictional data</span><button id="theme" type="button">Toggle theme</button><a href="https://github.com/BrenoFariasdaSilva/GitHub-Contribution-Analytics">Source repo</a></div></header><div class="layout"><aside><button id="menu" class="menu">Sections</button><nav id="nav" aria-label="Dashboard sections"></nav></aside><main><div class="toolbar"><label>Project <select id="project"><option value="all">All projects</option></select></label><label>Repository <select id="repo"><option value="all">All repositories</option></select></label><label>Contributor <select id="person"><option value="all">All contributors</option></select></label><button id="reset" type="button">Reset filters</button></div><section id="notice" class="notice"></section><div id="cards" class="cards"></div><div class="grid"><article class="panel chart-panel"><div id="chart" aria-label="Interactive Plotly chart"></div></article><article class="panel"><h2 id="table-title">Observed records</h2><div class="table-wrap"><table><thead id="thead"></thead><tbody id="tbody"></tbody></table></div><div class="pager"><button id="prev">Previous</button><span id="page"></span><button id="next">Next</button></div></article></div><p class="footnote">As of <span id="asof"></span>. Browser controls filter the precomputed synthetic snapshot; live collection, credentials, and local configuration changes require the Streamlit app.</p></main></div><script src="assets/plotly.min.js"></script><script src="assets/app.js"></script></body></html>"""

STYLES = """*{box-sizing:border-box}body{margin:0;background:#f6f8fa;color:#1f2328;font:14px/1.5 Inter,ui-sans-serif,system-ui,sans-serif}body.dark{background:#0d1117;color:#e6edf3}header{background:#24292f;color:#fff;padding:20px 28px;display:flex;justify-content:space-between;gap:20px;align-items:center}h1{font-size:24px;margin:3px 0 0}.eyebrow{color:#8b949e;font-size:12px;text-transform:uppercase;letter-spacing:.08em}.header-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.header-actions a{color:#fff}.badge{background:#238636;border-radius:999px;padding:5px 10px;font-size:12px}.layout{display:grid;grid-template-columns:260px 1fr;min-height:calc(100vh - 84px)}aside{background:#fff;border-right:1px solid #d0d7de;padding:18px 12px}.dark aside,.dark .panel,.dark .toolbar{background:#161b22;border-color:#30363d}nav button{display:block;width:100%;text-align:left;border:0;background:none;padding:8px 12px;border-radius:6px;color:inherit;cursor:pointer}nav button:hover,nav button.active{background:#ddf4ff;color:#0969da;font-weight:600}.dark nav button:hover,.dark nav button.active{background:#1f6feb33;color:#58a6ff}.menu{display:none}main{padding:24px;max-width:1600px;width:100%;margin:auto}.toolbar,.panel{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:14px}.toolbar{display:flex;gap:14px;align-items:end;flex-wrap:wrap}.toolbar label{display:flex;flex-direction:column;gap:4px;font-weight:600}select,button{font:inherit;border:1px solid #afb8c1;border-radius:6px;padding:7px 10px;background:inherit;color:inherit}button{cursor:pointer}.notice{padding:13px 0;color:#57606a}.dark .notice,.dark .footnote{color:#8b949e}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}.card{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:15px}.dark .card{background:#161b22;border-color:#30363d}.card b{display:block;font-size:24px;margin-top:5px}.grid{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(340px,1fr);gap:16px}.chart-panel{min-height:440px}.table-wrap{overflow:auto;max-height:430px}table{border-collapse:collapse;width:100%;font-size:12px}th,td{text-align:left;padding:8px;border-bottom:1px solid #d8dee4;white-space:nowrap}.dark th,.dark td{border-color:#30363d}.pager{display:flex;justify-content:space-between;align-items:center;padding-top:10px}.footnote{color:#57606a;margin-top:18px;font-size:12px}@media(max-width:900px){header{padding:16px;align-items:flex-start;flex-direction:column}.layout{display:block}aside{position:sticky;top:0;z-index:2;padding:8px;border-right:0;border-bottom:1px solid #d0d7de}.menu{display:block;width:100%}nav{display:none;max-height:55vh;overflow:auto;padding-top:6px}nav.open{display:block}main{padding:14px}.grid{grid-template-columns:1fr}.chart-panel{min-height:360px}}"""

APP_JS = r"""const state={data:null,route:'Overview',project:'all',repo:'all',person:'all',page:0,dark:false};const $=id=>document.getElementById(id);function esc(v){const e=document.createElement('span');e.textContent=String(v??'');return e.innerHTML}function rows(){let r=state.data.records.commits;if(state.project!=='all')r=r.filter(x=>x.project===state.project);if(state.repo!=='all')r=r.filter(x=>x.repo===state.repo);if(state.person!=='all')r=r.filter(x=>x.contributor===state.person);return r}function select(id,values,all){$(id).innerHTML=`<option value="all">${all}</option>`+values.map(v=>`<option>${esc(v)}</option>`).join('')}function init(){fetch('data.json').then(x=>x.json()).then(d=>{state.data=d;select('project',Object.keys(d.records.repositories.reduce((a,x)=>(a[x.project]=1,a),{})),'All projects');select('repo',d.records.repositories.map(x=>x.repo),'All repositories');select('person',d.contributors.map(x=>x.name),'All contributors');$('asof').textContent=d.as_of;buildNav();render()})}function buildNav(){const groups=[['Core sections',state.data.routes.slice(0,25)],['Research dashboards',state.data.routes.slice(25)]];$('nav').innerHTML=groups.map(([g,rs])=>`<div class="nav-group"><small>${g}</small>${rs.map(r=>`<button data-route="${esc(r)}">${esc(r)}</button>`).join('')}</div>`).join('');document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{state.route=b.dataset.route;state.page=0;location.hash=encodeURIComponent(state.route);render()})}function render(){document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.route===state.route));const r=rows(),repoCount=new Set(r.map(x=>x.repo)).size,people=new Set(r.map(x=>x.contributor)).size,churn=r.reduce((a,x)=>a+x.additions+x.deletions,0);$('cards').innerHTML=[['Commits',r.length],['Repositories',repoCount],['Contributors',people],['Churn',churn],['Records in scope',r.length]].map(x=>`<div class="card"><span>${x[0]}</span><b>${x[1].toLocaleString()}</b></div>`).join('');$('notice').textContent=state.route==='Configuration / Data Sources'?'Synthetic configuration is read-only here. Refresh, credentials, and local paths are unavailable on Pages.':state.route==='Export Reports'?'Downloadable CSV and JSON snapshot exports are available below; production report refresh remains local-only.':`${state.route}: precomputed synthetic observations filtered in the browser.`;const counts={};r.forEach(x=>counts[x.contributor]=(counts[x.contributor]||0)+1);const labels=Object.keys(counts),values=labels.map(x=>counts[x]);Plotly.newPlot('chart',[{x:labels,y:values,type:'bar',marker:{color:'#238636'},hovertemplate:'%{x}: %{y} commits<extra></extra>'}],{title:{text:state.route+' — synthetic observations'},paper_bgcolor:'transparent',plot_bgcolor:'transparent',font:{color:state.dark?'#e6edf3':'#1f2328'},margin:{t:54,l:50,r:20,b:60},autosize:true},{responsive:true,displaylogo:false});const view=r.slice(state.page*12,state.page*12+12);$('thead').innerHTML='<tr>'+['repo','project','contributor','date','message','churn'].map(x=>`<th>${x}</th>`).join('')+'</tr>';$('tbody').innerHTML=view.map(x=>`<tr><td>${esc(x.repo)}</td><td>${esc(x.project)}</td><td>${esc(x.contributor)}</td><td>${esc(x.date)}</td><td>${esc(x.message)}</td><td>${x.additions+x.deletions}</td></tr>`).join('');$('page').textContent=`Page ${state.page+1} of ${Math.max(1,Math.ceil(r.length/12))}`;$('prev').disabled=state.page===0;$('next').disabled=(state.page+1)*12>=r.length}['project','repo','person'].forEach(id=>$(id).onchange=e=>{state[id]=e.target.value;state.page=0;render()});$('reset').onclick=()=>{['project','repo','person'].forEach(id=>{state[id]='all';$(id).value='all'});state.page=0;render()};$('prev').onclick=()=>{state.page--;render()};$('next').onclick=()=>{state.page++;render()};$('theme').onclick=()=>{state.dark=!state.dark;document.body.classList.toggle('dark',state.dark);render()};$('menu').onclick=()=>document.querySelector('nav').classList.toggle('open');init();"""

APP_JS += r"""window.addEventListener('hashchange',()=>{const route=decodeURIComponent(location.hash.slice(1));if(state.data?.routes.includes(route)){state.route=route;render()}});const demoSync=setInterval(()=>{if(!state.data)return;const params=new URLSearchParams(location.search);for(const id of ['project','repo','person']){const value=params.get(id);if(value&&$(id).querySelector(`option[value="${CSS.escape(value)}"]`)){state[id]=value;$(id).value=value}}const route=decodeURIComponent(location.hash.slice(1));if(state.data.routes.includes(route))state.route=route;render();clearInterval(demoSync)},25);for(const id of ['project','repo','person'])$(id).addEventListener('change',()=>{const params=new URLSearchParams(location.search);params.set(id,state[id]);history.replaceState(null,'',`${location.pathname}?${params}#${encodeURIComponent(state.route)}`)});"""
