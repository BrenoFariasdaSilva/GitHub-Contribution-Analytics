"""Cross-platform project setup tasks used before the virtual environment exists."""

# Security boundary: Execute the explicitly selected local tool or user-approved package manager without a shell.

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git_available() -> bool:
    """Check that Git can actually run, not merely that a path exists."""
    executable = shutil.which("git")
    return bool(
        executable and subprocess.run([executable, "--version"], capture_output=True, check=False).returncode == 0  # noqa: S603
    )


def installation_command(system: str | None = None) -> list[str]:
    """Select an installed, supported package manager without changing the system."""
    system = system or platform.system()
    if system == "Linux":
        managers = {
            "apt-get": ["apt-get", "install", "-y", "git"],
            "dnf": ["dnf", "install", "-y", "git"],
            "yum": ["yum", "install", "-y", "git"],
            "pacman": ["pacman", "-S", "--noconfirm", "git"],
            "zypper": ["zypper", "--non-interactive", "install", "git"],
        }
        command = next((value for name, value in managers.items() if shutil.which(name)), None)
        if command is None:
            raise RuntimeError("No supported Linux package manager found; install Git with your distribution's manager")
        if hasattr(os, "geteuid") and os.geteuid() != 0:
            if not shutil.which("sudo"):
                raise RuntimeError("Git installation requires administrator rights; install Git or provide sudo")
            return ["sudo", *command]
        return command
    if system == "Darwin":
        if shutil.which("brew"):
            return ["brew", "install", "git"]
        if shutil.which("xcode-select"):
            return ["xcode-select", "--install"]
        raise RuntimeError("Install Homebrew or Apple's Command Line Tools, then install Git")
    if system == "Windows":
        managers = {
            "winget": [
                "winget",
                "install",
                "--id",
                "Git.Git",
                "-e",
                "--source",
                "winget",
                "--accept-package-agreements",
                "--accept-source-agreements",
            ],
            "choco": ["choco", "install", "git", "-y"],
            "scoop": ["scoop", "install", "git"],
        }
        command = next((value for name, value in managers.items() if shutil.which(name)), None)
        if command is None:
            raise RuntimeError("No supported Windows package manager found; install Git for Windows manually")
        return command
    raise RuntimeError(f"Automatic Git installation is unsupported on {system}; install Git manually")


def refresh_windows_path() -> None:
    """Discover common Git and GitHub CLI install locations after Windows installers update PATH externally."""
    candidates = [
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Git" / "cmd",
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Programs" / "Git" / "cmd",
        Path(os.environ.get("CHOCOLATEYINSTALL", "C:/ProgramData/chocolatey")) / "bin",
        Path.home() / "scoop" / "shims",
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "GitHub CLI",
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Microsoft" / "WinGet" / "Links",
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Programs" / "GitHub CLI",
    ]
    os.environ["PATH"] = os.pathsep.join(
        [str(path) for path in candidates if path.is_dir()] + [os.environ.get("PATH", "")]
    )


def windows_admin() -> bool:
    """Check whether Chocolatey can install packages in this terminal."""
    import ctypes

    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def ensure_git(*, install: bool = True) -> None:
    """Offer a transparent installation, honoring opt-out and explicit approval."""
    if git_available():
        print("Git is available")
        return
    if not install or os.environ.get("AUTO_INSTALL_GIT", "1") == "0":
        raise RuntimeError("Git executable missing; install Git manually or enable AUTO_INSTALL_GIT=1")
    command = installation_command()
    print(f"Git is missing. Proposed installation: {' '.join(command)}")
    if os.environ.get("GIT_INSTALL_APPROVED") != "1":
        try:
            answer = input("Run this installation command? [y/N] ").strip().lower()
        except EOFError as error:
            raise RuntimeError(
                "Git installation needs approval; set GIT_INSTALL_APPROVED=1 after reviewing the command"
            ) from error
        if answer not in {"y", "yes"}:
            raise RuntimeError("Git installation declined")
    if command[0] == "choco" and platform.system() == "Windows" and not windows_admin():
        raise RuntimeError("Chocolatey needs an administrator terminal; reopen one or use winget/Scoop")
    result = subprocess.run(command, check=False)  # noqa: S603
    if result.returncode:
        raise RuntimeError(f"Git installation failed with exit code {result.returncode}")
    if platform.system() == "Windows":
        refresh_windows_path()
    if not git_available():
        raise RuntimeError(
            "Installer finished but Git is not yet usable; complete any system dialog or restart your terminal"
        )
    print("Git is available")


def gh_path() -> str | None:
    """Resolve the same managed or system CLI used by analytics."""
    sys.path.insert(0, str(ROOT / "src"))
    from contribution_analytics.gh_executable import gh_executable

    return gh_executable(ROOT)


def gh_available() -> bool:
    """Verify that the GitHub CLI executable runs."""
    if platform.system() == "Windows":
        refresh_windows_path()
    executable = gh_path()
    try:
        return bool(
            executable
            and subprocess.run([executable, "--version"], capture_output=True, check=False, timeout=15).returncode == 0  # noqa: S603
        )
    except (OSError, subprocess.TimeoutExpired):
        return False


def gh_installation_command(system: str | None = None) -> list[str]:
    """Select a supported package manager for the official GitHub CLI package."""
    system = system or platform.system()
    managers = {
        "Linux": {
            "apt-get": ["apt-get", "install", "-y", "gh"],
            "dnf": ["dnf", "install", "-y", "gh"],
            "yum": ["yum", "install", "-y", "gh"],
            "pacman": ["pacman", "-S", "--noconfirm", "github-cli"],
            "zypper": ["zypper", "--non-interactive", "install", "gh"],
            "apk": ["apk", "add", "github-cli"],
        },
        "Darwin": {"brew": ["brew", "install", "gh"], "port": ["port", "install", "gh"]},
        "Windows": {
            "winget": [
                "winget",
                "install",
                "--id",
                "GitHub.cli",
                "-e",
                "--source",
                "winget",
                "--accept-package-agreements",
                "--accept-source-agreements",
            ],
            "choco": ["choco", "install", "gh", "-y"],
            "scoop": ["scoop", "install", "gh"],
        },
        "FreeBSD": {"pkg": ["pkg", "install", "-y", "gh"]},
    }
    command = next((cmd for name, cmd in managers.get(system, {}).items() if shutil.which(name)), None)
    if command is None:
        raise RuntimeError(f"No supported GitHub CLI installer on {system}; see https://cli.github.com/")
    if (system in {"Linux", "FreeBSD"} or command[0] == "port") and getattr(os, "geteuid", lambda: 0)() != 0:
        if not shutil.which("sudo"):
            raise RuntimeError("GitHub CLI installation requires administrator rights; see https://cli.github.com/")
        return ["sudo", *command]
    return command


def approve_gh_install(description: str) -> None:
    """Explain each installation method and require explicit approval before executing it."""
    print(description)
    if os.environ.get("GH_INSTALL_APPROVED") == "1":
        return
    try:
        answer = input("Proceed with GitHub CLI installation? [y/N] ").strip().lower()
    except EOFError as error:
        raise RuntimeError("GitHub CLI installation needs approval (GH_INSTALL_APPROVED=1)") from error
    if answer not in {"y", "yes"}:
        raise RuntimeError("GitHub CLI installation declined")


def install_managed_gh() -> None:
    """Offer the official checksum-verified binary when system installation is unavailable."""
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT))
    from contribution_analytics.gh_executable import local_gh
    from scripts.gh_release import install_release

    destination = local_gh(ROOT)
    approve_gh_install(f"Download the official GitHub CLI release from github.com/cli/cli to {destination}?")
    install_release(destination)
    if not gh_available():
        raise RuntimeError("GitHub CLI is not yet usable; see https://cli.github.com/")
    print("GitHub CLI (gh) is available in the project-local tools directory")


def ensure_gh(*, install: bool = True) -> None:
    """Prefer a package manager; fall back to a verified project-local release if needed."""
    if gh_available():
        print("GitHub CLI (gh) is available")
        return
    if not install or os.environ.get("AUTO_INSTALL_GH", "1") == "0":
        raise RuntimeError("GitHub CLI missing; see https://cli.github.com/ or enable AUTO_INSTALL_GH=1")
    try:
        command = gh_installation_command()
    except RuntimeError as error:
        print(f"Warning: {error}")
        install_managed_gh()
        return
    if command[0] == "choco" and platform.system() == "Windows" and not windows_admin():
        print("Chocolatey needs an administrator terminal; offering a project-local installation instead")
        install_managed_gh()
        return
    approve_gh_install(f"GitHub CLI is missing. Proposed installation: {' '.join(command)}")
    try:
        result = subprocess.run(command, check=False)  # noqa: S603
    except OSError:
        print("Warning: Could not start GitHub CLI installer")
    else:
        if result.returncode:
            print(f"Warning: GitHub CLI installer failed (exit {result.returncode})")
        elif gh_available():
            print("GitHub CLI (gh) is available")
            return
        else:
            print("Warning: Installer completed but GitHub CLI is not yet usable")
    install_managed_gh()


def ensure_configured_gh() -> None:
    """Keep Git-only analysis usable if optional GitHub setup is disabled or fails."""
    sys.path.insert(0, str(ROOT / "src"))
    from contribution_analytics.config import config_path, load_config

    config = load_config(config_path(None, ROOT))
    if not config.get("github_enabled", True):
        print("GitHub collection disabled in settings.yaml")
        return
    try:
        ensure_gh()
    except RuntimeError as error:
        print(f"Warning: {error}. Continuing with local Git analytics.")


def main() -> None:
    """Dispatch Git setup, configuration copying, or cache cleanup."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "check-git",
            "install-git",
            "ensure-git",
            "check-gh",
            "install-gh",
            "ensure-gh",
            "ensure-configured-gh",
            "gh-login",
            "config",
            "clean",
            "run",
        ],
    )
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "check-git":
        ensure_git(install=False)
    elif args.action in {"install-git", "ensure-git"}:
        ensure_git()
    elif args.action == "check-gh":
        ensure_gh(install=False)
    elif args.action in {"install-gh", "ensure-gh"}:
        ensure_gh()
    elif args.action == "ensure-configured-gh":
        ensure_configured_gh()
    elif args.action == "gh-login":
        ensure_gh()
        raise SystemExit(
            subprocess.run([gh_path() or "gh", "auth", "login", "--hostname", "github.com"], check=False).returncode  # noqa: S603
        )
    elif args.action == "config":
        destination = ROOT / "settings.yaml"
        if not destination.exists() and not os.environ.get("CONTRIBUTION_ANALYTICS_CONFIG"):
            legacy = ROOT / "config" / "settings.yaml"
            shutil.copyfile(legacy if legacy.is_file() else ROOT / "settings.example.yaml", destination)
    elif args.action == "run":
        if not args.command:
            raise RuntimeError("run requires a command")
        if platform.system() == "Windows":
            refresh_windows_path()
        raise SystemExit(subprocess.run(args.command, check=False).returncode)  # noqa: S603
    else:
        for name in (".pytest_cache", ".ruff_cache"):
            shutil.rmtree(ROOT / name, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
