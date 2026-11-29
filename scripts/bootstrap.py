"""Portable dependency setup and Make-independent application entry point."""

# Security boundary: Invoke only the selected local interpreter, fixed setup commands, or owned worker process.

from __future__ import annotations

import argparse
import os
import re
import signal
import subprocess
import sys
import uuid
from contextlib import contextmanager, suppress
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from contribution_analytics.performance import PerformanceRun  # noqa: E402
from scripts.setup_cache import browser_signature, mark, verified  # noqa: E402

PERFORMANCE: PerformanceRun | None = None
STARTUP_EVENTS: list[tuple[str, float, str]] = []


def run(*command: str) -> None:
    """Execute an argument vector and stop on failure."""
    subprocess.run(command, cwd=ROOT, check=True)  # noqa: S603


def chrome(install: bool = False, *, use_cache: bool = False) -> bool:
    """Verify PNG rendering with Kaleido; optionally install its supported browser."""
    stamp = ROOT / "data" / "cache" / "setup" / "chrome.json"
    signature = browser_signature()
    if use_cache and verified(stamp, signature):
        print("PNG renderer verification reused (same browser and renderer versions).", flush=True)
        return True
    import plotly.graph_objects as go

    def probe() -> bool:
        """Check the actual renderer, not merely whether a browser is installed."""
        try:
            return go.Figure(go.Scatter(x=[0], y=[0])).to_image(format="png").startswith(b"\x89PNG")
        except Exception:
            return False

    if probe():
        mark(stamp, signature)
        return True
    if install and os.environ.get("AUTO_INSTALL_CHROME", "1") != "0":
        approved = os.environ.get("CHROME_INSTALL_APPROVED") == "1"
        if not approved and sys.stdin.isatty():
            approved = input("Download Chrome for Testing via Kaleido? [y/N] ").lower() in {"y", "yes"}
        if approved:
            try:
                import kaleido

                kaleido.get_chrome_sync()
            except Exception:
                print("Chrome download failed; install Chrome/Chromium manually or set BROWSER_PATH.")
            available = probe()
            if available:
                mark(stamp, browser_signature())
            return available
    return False


def record_startup(label: str, elapsed: float, status: str = "complete") -> None:
    """Buffer early stages until the virtual environment can read the opt-in setting."""
    if PERFORMANCE:
        PERFORMANCE.record("startup", label, elapsed, status=status)
    else:
        STARTUP_EVENTS.append((label, elapsed, status))


def configure_performance(python: str) -> None:
    """Enable one local invocation ID across all child processes only when explicitly configured."""
    global PERFORMANCE
    if successful(python, str(ROOT / "scripts" / "startup_policy.py"), "--performance"):
        PERFORMANCE = PerformanceRun(ROOT, uuid.uuid4().hex)
        os.environ["CONTRIBUTION_ANALYTICS_RUN_ID"] = PERFORMANCE.run_id
        for label, elapsed, status in STARTUP_EVENTS:
            PERFORMANCE.record("startup", label, elapsed, status=status)
    STARTUP_EVENTS.clear()


@contextmanager
def stage(label: str):
    """Print elapsed wall time even if an operation fails or is interrupted."""
    print(f"[Startup] Starting {label}", flush=True)
    started = perf_counter()
    try:
        yield
    except BaseException:
        elapsed = perf_counter() - started
        record_startup(label, elapsed, "failed")
        print(f"[Startup] Failed/interrupted {label} after {elapsed:.1f}s", flush=True)
        raise
    else:
        elapsed = perf_counter() - started
        record_startup(label, elapsed)
        print(f"[Startup] Finished {label} in {elapsed:.1f}s", flush=True)


def successful(*command: str) -> bool:
    """Test an existing dependency without downloading anything or printing noisy probe output."""
    try:
        return (
            subprocess.run(  # noqa: S603
                command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False
            ).returncode
            == 0
        )
    except OSError:
        return False


def venv_python() -> str:
    """Reuse an existing compatible interpreter; create the environment only when absent."""
    env = ROOT / ".venv"
    python = str(env / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    if not Path(python).is_file():
        run(sys.executable, "-m", "venv", str(env))
    if not successful(python, "-c", "import sys; sys.exit(sys.version_info < (3, 12))"):
        raise RuntimeError("Existing .venv is unusable or older than Python 3.12; recreate it explicitly.")
    return python


def install_packages(python: str, *, fresh: bool = False) -> None:
    """Reuse satisfied requirements and check dependency consistency without querying PyPI."""
    requirements = str(ROOT / "requirements.txt")
    check = str(ROOT / "scripts" / "check_requirements.py")
    command = ("--fresh",) if fresh else ()
    if successful(python, check, requirements, *command):
        print("Python requirements already satisfied; skipping pip installation.", flush=True)
        return
    run(python, "-m", "pip", "install", "--disable-pip-version-check", "--no-user", "-r", requirements)
    run(python, check, requirements, "--fresh")


def launch_dashboard(python: str, started: float) -> None:
    """Relay Streamlit output and report startup time when its server announces a URL."""
    env = dict(os.environ, PYTHONUNBUFFERED="1", CONTRIBUTION_ANALYTICS_STARTED=str(started))
    # Refresh the machine PATH after Windows package managers have installed a dependency.
    if os.name == "nt":
        from project_setup import refresh_windows_path

        refresh_windows_path()
        env["PATH"] = os.environ["PATH"]
    command = (python, "-m", "streamlit", "run", "app.py")
    # Streamlit prints the URL only after its HTTP server starts. Do not count process lifetime.
    launch_started = perf_counter()
    with subprocess.Popen(  # noqa: S603
        command,
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    ) as process:
        if process.stdout is None:
            raise RuntimeError("Streamlit output pipe was not created")
        announced = False
        try:
            for line in process.stdout:
                print(line, end="", flush=True)
                clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line)
                if not announced and re.search(r"(?:Local URL|Network URL|External URL|URL):\s+https?://", clean):
                    announced = True
                    record_startup("command to server ready", perf_counter() - started)
                    record_startup("server startup", perf_counter() - launch_started)
                    print(
                        f"[Startup] Streamlit server announced readiness in {perf_counter() - launch_started:.1f}s; "
                        f"total command-to-server time: {perf_counter() - started:.1f}s",
                        flush=True,
                    )
        except KeyboardInterrupt:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
            raise
        code = process.wait()
        if not announced:
            print("[Startup] No Streamlit readiness URL observed; startup time unavailable.", flush=True)
        if code:
            raise SystemExit(code)


def cached_snapshot_exists() -> bool:
    """Recognize both legacy processed files and newly published generation directories."""
    folder = ROOT / "data" / "processed"
    marker = folder / "CURRENT"
    try:
        if marker.is_file():
            value = marker.read_text(encoding="utf-8").strip()
            if not re.fullmatch(r"[0-9a-f]{32}", value):
                return False
            folder = folder / "snapshots" / value
        return all((folder / name).is_file() for name in ("commits.csv", "files.csv", "loc.csv", "metadata.json"))
    except OSError:
        return False


def stop_worker(process) -> None:
    """Stop only the owned refresh subprocess tree when the dashboard exits."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)  # noqa: S603, S607
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait()


def launch_during_refresh(python: str, started: float) -> None:
    """Serve the previous generation while a supervised local worker refreshes it."""
    print("[Startup] Serving the last compatible snapshot; refreshing in a local worker.", flush=True)
    if os.name == "nt":
        from project_setup import refresh_windows_path

        refresh_windows_path()
    worker = subprocess.Popen([python, "scripts/refresh_worker.py"], cwd=ROOT, start_new_session=os.name != "nt")  # noqa: S603
    try:
        launch_dashboard(python, started)
    finally:
        stop_worker(worker)


def main() -> None:
    """Bootstrap dependencies or execute the application without GNU Make."""
    global PERFORMANCE
    PERFORMANCE = None
    STARTUP_EVENTS.clear()
    started = perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "run", "serve", "check-chrome", "ensure-chrome"])
    parser.add_argument("--fresh", action="store_true", help="Bypass persisted collector caches during run")
    parser.add_argument("--fresh-fast", action="store_true", help="Uncached collection with GraphQL")
    args = parser.parse_args()
    if args.fresh_fast:
        if args.fresh or args.action != "run":
            parser.error("--fresh-fast applies only to run and excludes --fresh")
        args.fresh = True
    if args.fresh and args.action not in {"run", "ensure-chrome"}:
        parser.error("--fresh applies to run or ensure-chrome only")
    if sys.version_info < (3, 12):  # noqa: UP036 - bootstrap also runs on unsupported interpreters.
        raise SystemExit("Python 3.12+ is required. Install it from https://www.python.org/downloads/.")
    if args.action.endswith("chrome"):
        available = chrome(args.action == "ensure-chrome", use_cache=args.action == "ensure-chrome" and not args.fresh)
        print("PNG renderer available" if available else "PNG renderer unavailable; Chrome/Chromium required.")
        if not available and args.action == "check-chrome":
            raise SystemExit(1)
        return
    setup = str(ROOT / "scripts" / "project_setup.py")
    if args.action == "serve":
        python = str(ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
        if not Path(python).is_file():
            raise RuntimeError("No virtual environment; run make install first.")
        if not cached_snapshot_exists():
            raise RuntimeError("No complete processed cache; run make first.")
        configure_performance(python)
        print("[Startup] Cache-only dashboard: no repository refresh or new exports.", flush=True)
        launch_dashboard(python, started)
        return
    with stage("Git check and configuration"):
        run(sys.executable, setup, "ensure-git")
        run(sys.executable, setup, "config")
    with stage("Python virtual environment and requirements"):
        python = venv_python()
        if args.fresh:
            install_packages(python, fresh=True)
        else:
            install_packages(python)
    configure_performance(python)
    with stage("GitHub CLI check"):
        run(python, setup, "ensure-configured-gh")
    with stage("PNG renderer check"):
        run(python, __file__, "ensure-chrome", *(("--fresh",) if args.fresh else ()))
    if args.action == "run":
        if not args.fresh and successful(python, str(ROOT / "scripts" / "startup_policy.py")):
            launch_during_refresh(python, started)
            return
        with stage("repository analysis"):
            command = ("--fresh",) if args.fresh else ()
            optimized = ("--optimized",) if args.fresh_fast else ()
            run(python, setup, "run", python, "main.py", "analyze", "--repo", "all", *command, *optimized)
        with stage("report generation"):
            run(python, setup, "run", python, "main.py", "export", "--all", *command)
        print("[Startup] Starting Streamlit server", flush=True)
        launch_dashboard(python, started)


if __name__ == "__main__":
    main()
