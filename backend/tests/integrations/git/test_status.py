"""git status: installed, its version, and whether it is recent enough for run worktrees."""

import subprocess

from charles.integrations.git import status as git


def _reply(monkeypatch, code=0, out="", exc=None):
    def run(argv, **_kw):
        assert argv == ["git", "--version"]
        if exc is not None:
            raise exc
        return subprocess.CompletedProcess(argv, code, out, "")

    monkeypatch.setattr(git.subprocess, "run", run)


def test_version_and_status(monkeypatch):
    monkeypatch.setattr(git.shutil, "which", lambda _name: "/usr/bin/git")
    _reply(monkeypatch, out="git version 2.47.1 (Apple Git-154)\n")
    assert git.version() == ("git version 2.47.1 (Apple Git-154)", (2, 47))
    assert git.status() == git.Status(path="/usr/bin/git", version="git version 2.47.1 (Apple Git-154)", supported=True)
    _reply(monkeypatch, out="git version 2.4.0\n")
    assert not git.status().supported  # no worktrees yet
    _reply(monkeypatch, out="git version next\n")
    assert git.version() is None
    _reply(monkeypatch, code=1)
    assert git.version() is None
    _reply(monkeypatch, exc=subprocess.TimeoutExpired(["git"], 10))
    assert git.version() is None


def test_status_without_git(monkeypatch):
    monkeypatch.setattr(git.shutil, "which", lambda _name: None)
    _reply(monkeypatch, exc=AssertionError("git is not on PATH: not called"))
    assert git.status() == git.Status(path=None, version=None, supported=False)
