"""Portable dependency setup and Make-independent application entry point."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*command: str) -> None:
    """Execute an argument vector and stop on failure."""
    subprocess.run(command, cwd=ROOT, check=True)


def chrome(install: bool = False) -> bool:
    """Verify PNG rendering with Kaleido; optionally install its supported browser."""
    import plotly.graph_objects as go

    def probe() -> bool:
        """Check the actual renderer, not merely whether a browser is installed."""
        try:
            return go.Figure(go.Scatter(x=[0], y=[0])).to_image(format="png").startswith(b"\x89PNG")
        except Exception:
            return False

    if probe():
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
            return probe()
    return False


def main() -> None:
    """Bootstrap dependencies or execute the application without GNU Make."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "run", "check-chrome", "ensure-chrome"])
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        raise SystemExit("Python 3.12+ is required. Install it from https://www.python.org/downloads/.")
    if args.action.endswith("chrome"):
        available = chrome(args.action == "ensure-chrome")
        print("PNG renderer available" if available else "PNG renderer unavailable; Chrome/Chromium required.")
        if not available and args.action == "check-chrome":
            raise SystemExit(1)
        return
    setup = str(ROOT / "scripts" / "project_setup.py")
    run(sys.executable, setup, "ensure-git")
    run(sys.executable, setup, "config")
    env = ROOT / ".venv"
    run(sys.executable, "-m", "venv", str(env))
    python = str(env / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    run(python, "-m", "pip", "install", "--no-user", "-r", str(ROOT / "requirements.txt"))
    run(python, setup, "ensure-configured-gh")
    run(python, __file__, "ensure-chrome")
    if args.action == "run":
        for command in [("main.py", "analyze", "--repo", "all"), ("main.py", "export", "--all"),
                        ("-m", "streamlit", "run", "app.py")]:
            run(python, setup, "run", python, *command)


if __name__ == "__main__":
    main()
