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
        i for i, c in enumerate(stages) if "main.py analyze" in c
    )
    assert "main.py export" in stages[-2]
    assert calls[-1] == ("venv-python", "launch")


def test_fresh_pipeline_passes_cache_bypass(monkeypatch):
    """An explicit refresh still installs, analyzes and exports, bypassing reusable data."""
    import sys

    calls = []
    monkeypatch.setattr(sys, "argv", ["bootstrap.py", "run", "--fresh"])
    monkeypatch.setattr(bootstrap, "venv_python", lambda: "venv-python")
    monkeypatch.setattr(bootstrap, "install_packages", lambda *a, **kw: None)
    monkeypatch.setattr(bootstrap, "run", lambda *args: calls.append(args))
    monkeypatch.setattr(bootstrap, "launch_dashboard", lambda *_: None)
    bootstrap.main()
    analyze = next(call for call in calls if "analyze" in call)
    assert analyze[-1] == "--fresh"


def test_launch_server_timing(monkeypatch, capsys):
    """Readiness is recorded only on a real server announcement, not child process exit."""
    import os
    from time import perf_counter

    class Child:
        """A simulated child with the same lifecycle interface as Popen."""

        stdout = iter(["Starting server\n", "  Local URL: http://localhost:8501\n"])

        def __enter__(self):
            """Enter simulated child context."""
            return self

        def __exit__(self, *args):
            """Exit simulated child context."""
            return False

        def wait(self):
            """Simulate normal server shutdown."""
            return 0

    def launch(*args, **kwargs):
        """Verify the child receives command start time and unbuffered output."""
        assert float(kwargs["env"]["CONTRIBUTION_ANALYTICS_STARTED"]) > 0
        assert kwargs["env"]["PYTHONUNBUFFERED"] == "1"
        return Child()

    if os.name == "nt":
        monkeypatch.syspath_prepend(str(bootstrap.ROOT / "scripts"))
    monkeypatch.setattr(bootstrap.subprocess, "Popen", launch)
    bootstrap.launch_dashboard("python", perf_counter())
    assert "total command-to-server time:" in capsys.readouterr().out


def test_optimized_fresh_pipeline_passes_bypass_and_graphql(monkeypatch):
    """The optimized cold mode bypasses caches for both analysis and exports."""
    import sys

    calls = []
    monkeypatch.setattr(sys, "argv", ["bootstrap.py", "run", "--fresh-fast"])
    monkeypatch.setattr(bootstrap, "venv_python", lambda: "venv-python")
    monkeypatch.setattr(bootstrap, "install_packages", lambda *a, **kw: None)
    monkeypatch.setattr(bootstrap, "run", lambda *args: calls.append(args))
    monkeypatch.setattr(bootstrap, "launch_dashboard", lambda *_: None)
    bootstrap.main()
    analyze = next(call for call in calls if "analyze" in call)
    export = next(call for call in calls if "export" in call)
    assert analyze[-2:] == ("--fresh", "--optimized")
    assert export[-1] == "--fresh"
