"""The runner end to end: git worktrees and the database, the CLI a fake script run by a fake tmux of real processes."""

import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from charles.core import clock
from charles.integrations.agent_cli import launcher
from charles.integrations.git import worktree
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.tasks.domain.model import Leftover
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service import runner as runner_module
from tests.utils.runs import GIT_ENV
from tests.utils.runs import get
from tests.utils.runs import git
from tests.utils.runs import git_repo
from tests.utils.runs import make_runner
from tests.utils.runs import make_runner_for
from tests.utils.runs import reconcile_orphans
from tests.utils.runs import wait_done


def add(database, project, **kw):
    with database.session() as db:
        t = Task(
            title=kw.pop("title", "T"),
            prompt=kw.pop("prompt", "do it"),
            project_dir=str(project),
            status=kw.pop("status", "queued"),
            mode="auto",
            created_at=clock.now(),
            updated_at=clock.now(),
            **kw,
        )
        db.add(t)
        db.flush()
        return t.id


def test_runs_in_worktree_with_known_session(database, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    script = "import os,sys; print(sys.argv[1], sys.argv[2], os.getcwd())"
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", script, launcher.PROMPT, launcher.SESSION_ID]
    )
    tid = add(database, repo, cli="fake", prompt="hello", title="Fix CI")
    assert make_runner(database, limit=1).step() == 1
    t = wait_done(database, tid)
    assert t.status == "done"
    assert t.exit_code == 0
    assert t.worktree_path == str(repo / ".charles" / "worktrees" / f"run-{tid}")
    assert t.worktree_path in t.result
    assert t.result.rstrip().endswith("Worktree removed.")  # clean and nothing new: gone, branch too
    assert not Path(t.worktree_path).exists()
    assert git(repo, "branch", "--list", f"charles/run-{tid}") == ""
    with database.session() as db:
        session = db.get(AgentSession, t.session_id)
        assert session.origin == "charles"
        assert session.title == "Fix CI"
        assert session.external_id in t.result  # the CLI got the same session id


def test_runner_passes_the_model_flag(database, tmp_path, monkeypatch):
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import sys; print(sys.argv[1:])", launcher.PROMPT]
    )
    monkeypatch.setitem(launcher.MODEL_FLAG, "fake", "--model")
    tid = add(database, tmp_path, cli="fake", prompt="hi", model="opus")
    assert make_runner(database).step() == 1
    assert wait_done(database, tid).result.strip() == "['hi', '--model', 'opus']"


def test_runner_passes_model_and_effort(database, tmp_path, monkeypatch):
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import sys; print(sys.argv[1:])", launcher.PROMPT]
    )
    monkeypatch.setitem(launcher.MODEL_FLAG, "fake", "--model")
    monkeypatch.setitem(launcher.EFFORT_FLAG, "fake", "--effort")
    monkeypatch.setitem(launcher.ALLOWED_TOOLS_FLAG, "fake", "--allowedTools")
    tid = add(
        database, tmp_path, cli="fake", prompt="hi", model="opus", effort="high", allowed_tools=["Bash(git:*)", "Read"]
    )
    assert make_runner(database).step() == 1
    assert (
        wait_done(database, tid).result.strip()
        == "['hi', '--model', 'opus', '--effort', 'high', '--allowedTools', 'Bash(git:*),Read,Bash(charles propose:*),Bash(charles proposal:*)']"
    )


def test_failure_capacity_and_no_session_template(database, tmp_path, monkeypatch):
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import sys; sys.exit(3)", launcher.PROMPT]
    )
    first = add(database, tmp_path, cli="fake")
    add(database, tmp_path, cli="fake")
    runner = make_runner(database, limit=1)
    assert runner.step() == 1
    assert runner.step() == 0  # at capacity
    t = wait_done(database, first)
    assert t.status == "failed"
    assert t.exit_code == 3
    assert t.session_id is None


def test_cannot_start(database, tmp_path, monkeypatch):
    unknown = add(database, tmp_path, cli="nope")
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "missing", ["/no/such/binary", launcher.PROMPT])
    missing = add(database, tmp_path, cli="missing")
    make_runner(database).step()
    assert "cannot start" in get(database, unknown).result
    assert get(database, missing).status == "failed"


def test_worktree_failure_and_reuse(database, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    (repo / ".charles" / "worktrees" / "run-1").mkdir(parents=True)  # exists: reused as is
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "pass", launcher.PROMPT])
    subprocess.run(["git", "branch", "charles/run-2"], cwd=repo, check=True)
    add(database, repo, cli="fake")
    second = add(database, repo, cli="fake")
    make_runner(database, limit=5).step()
    assert "worktree add failed" in get(database, second).result


def test_changed_or_deleted_while_running(database, tmp_path, monkeypatch):
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import time; time.sleep(0.3)", launcher.PROMPT]
    )
    stopped = add(database, tmp_path, cli="fake")
    deleted = add(database, tmp_path, cli="fake")
    make_runner(database, limit=5).step()
    with database.session() as db:
        db.get(Task, stopped).status = "failed"
        db.delete(db.get(Task, deleted))
    time.sleep(0.6)
    assert get(database, stopped).exit_code is None


def test_a_cli_that_exits_at_once_is_never_left_running(database, tmp_path, monkeypatch):
    """The first run's process ends while the step still starts the second one: its waiter must see it running."""
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import sys; sys.exit(2)", launcher.PROMPT]
    )
    first = add(database, tmp_path, cli="fake")
    second = add(database, tmp_path, cli="fake")
    runner = make_runner(database)
    watched, waited = threading.Event(), threading.Event()
    real_watch, real_wait, real_prepare = runner.watch, runner._wait, worktree.prepare_workdir

    def watch(run_id, project_dir, launch):
        if run_id == first:
            watched.set()
        real_watch(run_id, project_dir, launch)

    def wait(run_id, *args):
        try:
            real_wait(run_id, *args)
        finally:
            if run_id == first:
                waited.set()

    def prepare(run_id, project_dir, worktree_path):
        if run_id == second and watched.is_set():
            waited.wait(5)  # the first run's waiter is done before the step commits
        return real_prepare(run_id, project_dir, worktree_path)

    monkeypatch.setattr(runner, "watch", watch)
    monkeypatch.setattr(runner, "_wait", wait)
    monkeypatch.setattr(worktree, "prepare_workdir", prepare)
    assert runner.step() == 2
    assert (wait_done(database, first).status, wait_done(database, first).exit_code) == ("failed", 2)
    assert wait_done(database, second).status == "failed"


def test_orphans(database, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "x", launcher.PROMPT])
    dead = subprocess.Popen(["true"])
    dead.wait()
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        gone_dir, alive_dir = (worktree.prepare_workdir(run_id, str(repo), None) for run_id in (1, 2))
        gone = add(database, repo, status="running", cli="fake", pid=dead.pid, worktree_path=gone_dir)
        left = add(database, repo, status="running", cli="fake", pid=alive.pid, worktree_path=alive_dir)
        assert reconcile_orphans(database) == 2
        t = get(database, gone)
        assert (t.status, t.pid) == ("failed", None)
        assert t.result.endswith("Worktree removed.")  # as after a normal end
        assert not Path(gone_dir).exists()
        t = get(database, left)
        assert (t.status, t.pid) == ("failed", None)
        assert f"pid {alive.pid}" in t.result  # not killed silently: the user sees it
        assert Path(alive_dir).exists()  # its agent may still be working there
        assert alive.poll() is None
    finally:
        alive.kill()
        alive.wait()


def run_in_worktree(database, repo, monkeypatch, script):
    """Run ``script`` (a shell line) as the agent, inside the run's worktree; the finished run."""
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", ["sh", "-c", script, launcher.PROMPT])
    monkeypatch.setattr(os, "environ", GIT_ENV)
    tid = add(database, repo, cli="fake")
    assert make_runner(database).step() == 1
    return wait_done(database, tid)


COMMIT = "git commit -q --allow-empty -m work"


@pytest.mark.parametrize(
    ("script", "kept", "note"),
    [
        ("touch new.txt", True, "uncommitted changes"),
        (f"git checkout -q --detach && {COMMIT}", True, "commits not on any branch"),
        (COMMIT, False, "branch charles/run-1 kept: its commits are not pushed"),
        (f"git checkout -q -b fix && {COMMIT}", False, "Worktree removed."),  # its own branch holds the work
    ],
)
def test_worktree_is_removed_only_when_nothing_is_lost(database, tmp_path, monkeypatch, script, kept, note):
    repo = git_repo(tmp_path / "repo")
    t = run_in_worktree(database, repo, monkeypatch, script)
    assert note in t.result
    assert Path(t.worktree_path).exists() is kept


def test_worktree_kept_when_git_refuses(database, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    real = worktree._git

    def refuse(*args, cwd):
        if args[:2] == ("worktree", "remove"):
            return subprocess.CompletedProcess(args, 1, "", "locked")
        return real(*args, cwd=cwd)

    monkeypatch.setattr(worktree, "_git", refuse)
    t = run_in_worktree(database, repo, monkeypatch, "true")
    assert "Worktree kept" in t.result
    assert "locked" in t.result


def time_out(real, when):
    """``_git`` that times out on the calls ``when`` picks, like a hung ``git``."""

    def fake(*args, cwd):
        if when(args):
            raise subprocess.TimeoutExpired(["git", *args], 60)
        return real(*args, cwd=cwd)

    return fake


def test_a_git_timeout_fails_only_its_run(database, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "pass", launcher.PROMPT])
    first = add(database, repo, cli="fake")
    second = add(database, repo, cli="fake")
    hung = time_out(worktree._git, lambda args: args[:2] == ("worktree", "add") and args[2].endswith(f"run-{second}"))
    monkeypatch.setattr(worktree, "_git", hung)
    runner = make_runner(database)
    assert runner.step() == 2
    assert runner._processes == {}  # the first run's terminal is followed
    assert wait_done(database, first).status == "done"
    failed = get(database, second)
    assert (failed.status, failed.result) == ("failed", "git worktree timed out")


def test_a_git_timeout_while_cleaning_up_still_ends_the_run(database, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    monkeypatch.setattr(worktree, "_git", time_out(worktree._git, lambda args: args[0] == "status"))
    t = run_in_worktree(database, repo, monkeypatch, "true")
    assert t.status == "done"
    assert f"Worktree kept at {t.worktree_path}: git status timed out." in t.result


def test_a_run_ends_even_when_cleaning_up_fails(database, tmp_path, monkeypatch):
    def broken(*args):
        raise RuntimeError("disk gone")

    monkeypatch.setattr(worktree, "remove_worktree", broken)
    t = run_in_worktree(database, git_repo(tmp_path / "repo"), monkeypatch, "true")
    assert t.status == "done"
    assert "could not clean up" in t.result


def test_a_process_never_watched_is_killed(database, tmp_path, monkeypatch, process_terminal):
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES,
        "fake",
        [sys.executable, "-c", "import time; time.sleep(30)", launcher.PROMPT, launcher.SESSION_ID],
    )

    def broken(self, **kw):
        raise RuntimeError("database gone")

    monkeypatch.setattr(Task, "start", broken)
    tid = add(database, tmp_path, cli="fake")
    runner = make_runner(database)
    started = []
    real_start = process_terminal.start

    def start(name, argv, **kw):
        pid = real_start(name, argv, **kw)
        started.append(process_terminal.processes[name])
        return pid

    monkeypatch.setattr(runner_module.tmux, "start", start)
    with pytest.raises(RuntimeError, match="database gone"):
        runner.step()
    assert runner._processes == {}
    assert started[0].poll() is not None  # its terminal closed: its run is queued again and would start twice
    assert get(database, tid).status == "queued"


def test_a_watcher_that_cannot_start_fails_only_its_run(database, tmp_path, monkeypatch, process_terminal):
    """The runs are committed as running: the others are still followed, and that one ends instead of hanging."""
    monkeypatch.setitem(
        launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import time; time.sleep(0.3)", launcher.PROMPT]
    )
    first, second, third = (add(database, tmp_path, cli="fake") for _ in range(3))

    class Thread(threading.Thread):
        def start(self):
            if self._args[:1] == (first,):
                raise RuntimeError("can't start new thread")
            super().start()

    started = {}
    real_start = process_terminal.start

    def start(name, argv, **kw):
        pid = real_start(name, argv, **kw)
        started[name] = process_terminal.processes[name]
        return pid

    monkeypatch.setattr(runner_module.tmux, "start", start)
    monkeypatch.setattr(runner_module, "threading", SimpleNamespace(Thread=Thread, Lock=threading.Lock))
    runner = make_runner(database)
    assert runner.step() == 3
    assert runner._processes == {}
    process = started[f"charles-run-{first}"]
    failed = get(database, first)
    assert (failed.status, failed.pid) == ("failed", None)
    assert failed.result == f"Charles could not follow the run's process (pid {process.pid}), so it stopped it."
    assert process.wait(5) is not None  # nobody follows it: its terminal closed
    assert [wait_done(database, tid).status for tid in (second, third)] == ["done", "done"]


def test_releasing_worktrees_in_the_background_goes_on_after_a_failure(database, tmp_path, monkeypatch):
    broken = add(database, tmp_path, status="failed", result="r")
    fine = add(database, tmp_path, status="failed", result="r")
    nothing = add(database, tmp_path, status="failed", result="r")

    def remove(run_id, workdir, project_dir):
        if run_id == broken:
            raise RuntimeError("disk gone")
        return "Worktree removed." if run_id == fine else None

    monkeypatch.setattr(worktree, "remove_worktree", remove)
    runner = make_runner(database)
    runner.wait_released(1)  # nothing to wait for yet
    runner.release_later([Leftover(run_id, f"/w/{run_id}", str(tmp_path)) for run_id in (broken, fine, nothing)])
    runner.wait_released(5)
    assert [get(database, run_id).result for run_id in (broken, fine, nothing)] == [
        "r",
        "r\n\nWorktree removed.",
        "r",
    ]


def test_disabled_cli_fails_to_launch(database, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "print(1)", launcher.PROMPT])
    tid = add(database, repo, cli="fake")
    make_runner_for(database, clis={"claude"}).step()
    t = wait_done(database, tid)
    assert t.status == "failed"
    assert "fake is turned off in Charles" in t.result


def test_no_tmux_fails_the_run(database, tmp_path, monkeypatch):
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "print(1)", launcher.PROMPT])
    monkeypatch.setattr(runner_module.tmux, "available", lambda: False)
    tid = add(database, git_repo(tmp_path / "repo"), cli="fake")
    make_runner(database).step()
    t = wait_done(database, tid)
    assert (t.status, t.result) == (
        "failed",
        "Charles needs tmux 3.2 or later to run agents: install it (brew install tmux)",
    )
