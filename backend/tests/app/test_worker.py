"""Worker sub-steps must remain independent within a tick."""

import logging
from pathlib import Path
import subprocess
import threading
from unittest.mock import Mock

import pytest

from charles.app import worker
from charles.app.worker import Worker
from charles.core import clock
from charles.integrations.git import worktree
from charles.modules.proposals.domain.commands import SettleProposals
from charles.modules.sessions.domain.commands import MarkLive
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service.handlers.command_handlers import ORPHANED
from tests.conftest import fake_detector
from tests.conftest import fake_factory
from tests.utils.settings import turn_off_cli


@pytest.mark.parametrize("failing_step", ["pi", "opencode"])
def test_fast_step_continues_after_failure(settings, database, monkeypatch, caplog, failing_step):
    w = Worker(settings, database, fake_factory, fake_detector)
    calls = []

    def step(name):
        def run(*_args, **_kwargs):
            calls.append(name)
            if name == failing_step:
                raise RuntimeError("scan failed")

        return run

    monkeypatch.setattr(worker.claude_registry, "scan", step("claude registry"))
    monkeypatch.setattr(worker.pi, "scan_live", step("pi"))
    monkeypatch.setattr(worker.opencode, "scan_live", step("opencode"))
    bus = Mock()
    monkeypatch.setattr(worker, "bootstrap", lambda _database: bus)
    monkeypatch.setattr(worker, "run_due_schedules", step("schedules"))
    monkeypatch.setattr(w.runner, "step", step("runner"))

    with caplog.at_level(logging.ERROR, logger=worker.__name__):
        w.fast_step()

    assert calls == ["claude registry", "pi", "opencode", "schedules", "runner"]
    assert len(caplog.records) == 1
    assert failing_step in caplog.records[0].message
    assert caplog.records[0].exc_info is not None


def test_slow_step_continues_after_claude_failure(settings, database, monkeypatch, caplog):
    w = Worker(settings, database, fake_factory, fake_detector)
    calls = []

    def claude(*_args):
        calls.append("claude")
        raise RuntimeError("scan failed")

    monkeypatch.setattr(worker.claude_code, "scan", claude)
    monkeypatch.setattr(worker.opencode, "scan", lambda *_args, **_kw: calls.append("opencode"))
    monkeypatch.setattr(worker.pi, "scan", lambda *_args: calls.append("pi"))

    with caplog.at_level(logging.ERROR, logger=worker.__name__):
        w.slow_step()

    assert calls == ["claude", "opencode", "pi"]
    assert len(caplog.records) == 1
    assert "claude" in caplog.records[0].message
    assert caplog.records[0].exc_info is not None


def test_provider_step_continues_after_failure(settings, database, monkeypatch, caplog):
    w = Worker(settings, database, fake_factory, fake_detector)
    calls = []

    def refresh(*_args):
        calls.append("refresh stale status")
        raise RuntimeError("provider failed")

    def sync(*_args):
        calls.append("sync due")

    bus = Mock()
    bus.handle.side_effect = lambda _command: calls.append("settle proposals")
    monkeypatch.setattr(worker, "bootstrap", lambda _database: bus)
    monkeypatch.setattr(worker, "refresh_stale_status", refresh)
    monkeypatch.setattr(worker, "sync_due", sync)

    with caplog.at_level(logging.ERROR, logger=worker.__name__):
        w.provider_step()

    assert calls == ["refresh stale status", "sync due", "settle proposals"]
    bus.handle.assert_called_once_with(SettleProposals())
    assert len(caplog.records) == 1
    assert "refresh stale status" in caplog.records[0].message
    assert caplog.records[0].exc_info is not None


def orphan(database, tmp_path) -> tuple[int, Path]:
    """A run a previous Charles left running in a worktree, its process gone."""
    workdir = tmp_path / "repo" / ".charles" / "worktrees" / "run-1"
    workdir.mkdir(parents=True)
    with database.session() as db:
        task = Task(
            title="T",
            prompt="p",
            project_dir=str(tmp_path / "repo"),
            status="running",
            worktree_path=str(workdir),
            created_at=clock.now(),
            updated_at=clock.now(),
        )
        db.add(task)
        db.flush()
        return task.id, workdir


def test_startup_survives_git_that_cannot_run(settings, database, tmp_path, monkeypatch):
    run_id, workdir = orphan(database, tmp_path)

    def missing(*args, cwd):
        raise FileNotFoundError(2, "No such file or directory", "git")

    monkeypatch.setattr(worktree, "_git", missing)
    w = Worker(settings, database, fake_factory, fake_detector)
    w.loops = []
    w.start()
    w.runner.wait_released(5)
    with database.session() as db:
        task = db.get(Task, run_id)
        assert task.status == "failed"
        assert task.result == (
            f"{ORPHANED}\n\nWorktree kept at {workdir}: git could not run ([Errno 2] No such file or directory: 'git')."
        )


def test_startup_does_not_wait_for_git(settings, database, tmp_path, monkeypatch):
    run_id, workdir = orphan(database, tmp_path)
    release = threading.Event()

    def slow(*args, cwd):
        release.wait(10)
        return subprocess.CompletedProcess(args, 1, "", "")

    monkeypatch.setattr(worktree, "_git", slow)
    w = Worker(settings, database, fake_factory, fake_detector)
    w.loops = []
    starting = threading.Thread(target=w.start, daemon=True)
    starting.start()
    try:
        starting.join(2)
        assert not starting.is_alive(), "startup waited for git"
        with database.session() as db:
            assert (db.get(Task, run_id).status, db.get(Task, run_id).result) == ("failed", ORPHANED)
    finally:
        release.set()
        starting.join(5)
    w.runner.wait_released(5)
    with database.session() as db:
        assert db.get(Task, run_id).result == f"{ORPHANED}\n\nWorktree kept at {workdir}: uncommitted changes."


def test_disabled_cli_is_never_read_and_goes_offline(settings, database, monkeypatch):
    turn_off_cli(database, "opencode")
    w = Worker(settings, database, fake_factory, fake_detector)
    calls = []
    for module, name in (
        (worker.claude_registry, "scan"),
        (worker.pi, "scan_live"),
        (worker.opencode, "scan_live"),
        (worker.codex, "scan_live"),
        (worker.claude_code, "scan"),
        (worker.pi, "scan"),
        (worker.opencode, "scan"),
        (worker.codex, "scan"),
    ):
        monkeypatch.setattr(module, name, lambda *_a, _k=f"{module.__name__}.{name}", **_kw: calls.append(_k))
    bus = Mock()
    monkeypatch.setattr(worker, "bootstrap", lambda _database: bus)
    monkeypatch.setattr(worker, "run_due_schedules", lambda *_a: None)
    monkeypatch.setattr(w.runner, "step", lambda: 0)

    w.fast_step()
    w.slow_step()

    assert not any("opencode" in call for call in calls)
    assert len(calls) == 6  # claude, pi and codex: live and transcripts
    bus.handle.assert_any_call(MarkLive(cli="opencode", live=()))
    assert w.runner.clis() == {"claude", "codex", "pi"}


def test_runs_are_followed_through_their_sessions(settings, database):
    w = Worker(settings, database, fake_factory, fake_detector)
    assert w.runner.probe is not None
