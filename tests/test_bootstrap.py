"""Test the portable setup without changing the host system."""
import subprocess

from scripts import bootstrap


def test_run_uses_argument_vector(monkeypatch):
    """Paths with spaces are passed as arguments, never shell strings."""
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    bootstrap.run("python with spaces", "main.py")
    assert calls == [((("python with spaces", "main.py"),), {"cwd": bootstrap.ROOT, "check": True})]
