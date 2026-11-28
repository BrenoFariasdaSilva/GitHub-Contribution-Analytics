"""Test the portable setup without changing the host system."""
import subprocess

from scripts import bootstrap


def test_run_uses_argument_vector(monkeypatch):
    """Paths with spaces are passed as arguments, never shell strings."""
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    bootstrap.run("python with spaces", "main.py")
    assert calls == [((("python with spaces", "main.py"),), {"cwd": bootstrap.ROOT, "check": True})]


def test_satisfied_environment_skips_pip(monkeypatch):
    """A healthy installed environment is checked locally, not reinstalled."""
    calls = []
    monkeypatch.setattr(bootstrap, "successful", lambda *args: True)
    monkeypatch.setattr(bootstrap, "run", lambda *args: calls.append(args))
    bootstrap.install_packages("python")
    assert not calls


def test_bootstrap_run_order(monkeypatch):
    """The Make-independent path checks prerequisites, analyzes, exports and launches in order."""
    import sys

    calls = []
    monkeypatch.setattr(sys, "argv", ["bootstrap.py", "run"])
    monkeypatch.setattr(bootstrap, "venv_python", lambda: "venv-python")
    monkeypatch.setattr(bootstrap, "install_packages", lambda python: calls.append((python, "packages")))
    monkeypatch.setattr(bootstrap, "run", lambda *args: calls.append(args))
    monkeypatch.setattr(bootstrap, "launch_dashboard", lambda python, started: calls.append((python, "launch")))
    bootstrap.main()
    stages = [" ".join(call) for call in calls]
    assert next(i for i, c in enumerate(stages) if "ensure-configured-gh" in c) < next(
        i for i, c in enumerate(stages) if "main.py analyze" in c)
    assert "main.py export" in stages[-2]
    assert calls[-1] == ("venv-python", "launch")
