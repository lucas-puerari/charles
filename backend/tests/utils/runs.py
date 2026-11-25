"""Builders for run tests: git repositories on disk, the runner wired to a real bus, and waiting for a run."""

import os
import subprocess
import time

from charles.app.bootstrap import bootstrap
from charles.integrations.tmux import client as tmux
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service.runner import Runner
from charles.modules.tasks.service.runner import Turn

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def git_repo(path):
    path.mkdir(parents=True)
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "init"]):
        subprocess.run(["git", *args], cwd=path, check=True, env=GIT_ENV)
    return path


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True, env=GIT_ENV
    ).stdout.strip()


class ProcessTmux:
    """Charles' tmux server, faked with real processes: each terminal runs its argv, its pane dies when it exits.

    What the process prints is kept by pid, for :class:`ProcessProbe` to give as the agent's last answer.
    """

    def __init__(self) -> None:
        self.processes: dict[str, subprocess.Popen[str]] = {}
        self.outputs: dict[int, str] = {}

    def available(self) -> bool:
        return True

    def start(self, name, argv, *, cwd, env=None, keep_dead=False):
        process = subprocess.Popen(
            argv,
            cwd=cwd,
            env={**os.environ, **(env or {})},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.processes[name] = process
        return process.pid

    def pane(self, name):
        process = self.processes.get(name)
        if process is None:
            return None
        if process.poll() is None:
            return tmux.Pane(session=name, pid=process.pid, dead=False, exit_status=None)
        if process.pid not in self.outputs:
            self.outputs[process.pid] = process.communicate()[0]
        return tmux.Pane(session=name, pid=None, dead=True, exit_status=process.returncode)

    def close(self, name):
        process = self.processes.pop(name, None)
        if process is None:
            return False
        if process.poll() is None:
            process.kill()
        if process.pid not in self.outputs:
            self.outputs[process.pid] = process.communicate()[0]
        return True


class ProcessProbe:
    """The run's session as the sessions module sees it here: never known (the run ends when its process does)."""

    def __init__(self, terminal: ProcessTmux) -> None:
        self.terminal = terminal

    def turn(self, run_id, pid) -> Turn | None:
        return None

    def last_answer(self, run_id, pid, since) -> str | None:
        return self.terminal.outputs.get(pid) or None


# The fake terminal of the current test (``tests/modules/tasks/service/conftest.py`` sets it).
TERMINAL: list[ProcessTmux] = []


def make_runner(database, limit: int = 5, *, clis=None) -> Runner:
    """The runner as the worker builds it, its runs in the current test's fake terminal."""
    return Runner(
        database,
        lambda deps: bootstrap(database, dependencies=deps),
        limit=limit,
        probe=ProcessProbe(TERMINAL[-1]),
        poll_s=0.01,
        clis=(lambda: clis) if clis is not None else None,
    )


def make_runner_for(database, *, clis) -> Runner:
    """The runner allowed to start only ``clis``."""
    return make_runner(database, clis=clis)


def reconcile_orphans(database) -> int:
    """What the worker does at startup, then waits for the worktrees to go (it happens in the background)."""
    runner = make_runner(database)
    orphans = runner.reconcile_orphans()
    runner.wait_released(10)
    return orphans


def get(database, task_id):
    with database.session() as db:
        return db.get(Task, task_id)


def wait_done(database, tid):
    for _ in range(100):
        t = get(database, tid)
        if t.status not in {"queued", "running"}:
            return t
        time.sleep(0.05)
    raise AssertionError("run did not finish")
