"""Runs in a terminal: the CLI's TUI in tmux (faked here), ended when its turn is over, with real worktrees."""

from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field
from datetime import UTC
from datetime import datetime
from datetime import timedelta
import json
import threading
from types import SimpleNamespace

import pytest

from charles.app.bootstrap import bootstrap
from charles.core import clock
from charles.integrations.agent_cli import launcher
from charles.integrations.tmux import client as tmux
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service import runner as runner_module
from charles.modules.tasks.service.runner import CLOSED
from charles.modules.tasks.service.runner import Runner
from charles.modules.tasks.service.runner import Turn
from tests.utils.runs import get
from tests.utils.runs import git_repo
from tests.utils.runs import wait_done


@dataclass
class FakeTmux:
    """Charles' tmux server: sessions started, closed, and each pane's state as a test sets it."""

    started: list[tuple[str, list[str], str, dict, bool]] = field(default_factory=list)
    closed: list[str] = field(default_factory=list)
    panes: dict[str, tmux.Pane] = field(default_factory=dict)
    fail: str | None = None
    shown: str = ""

    def start(self, name, argv, *, cwd, env=None, keep_dead=False):
        if self.fail:
            raise tmux.TerminalError(self.fail)
        self.started.append((name, list(argv), cwd, dict(env or {}), keep_dead))
        self.panes[name] = tmux.Pane(session=name, pid=900, dead=False, exit_status=None)
        return 900

    def pane(self, name):
        return self.panes.get(name)

    def screen(self, _name):
        return self.shown

    def close(self, name):
        self.closed.append(name)
        return self.panes.pop(name, None) is not None

    def exit(self, name, status):
        self.panes[name] = tmux.Pane(session=name, pid=900, dead=True, exit_status=status)


class Probe:
    """The run's session as the sessions module would report it, step by step: each ``turn`` call takes the next."""

    def __init__(self, turns: list[Turn | None], answer: str | None = "All done.", on_end: Callable | None = None):
        self.turns, self.answer, self.on_end = list(turns), answer, on_end
        self.asked: list[tuple[int, int]] = []
        self.since: list[datetime] = []

    def turn(self, run_id, pid):
        self.asked.append((run_id, pid))
        if len(self.turns) > 1:
            return self.turns.pop(0)
        if self.on_end is not None:
            self.on_end()
        return self.turns[0]

    def last_answer(self, run_id, pid, since):
        self.since.append(since)
        return self.answer


@pytest.fixture
def terminal(monkeypatch):
    fake = FakeTmux()
    for name in ("start", "pane", "close", "screen"):
        monkeypatch.setattr(runner_module.tmux, name, getattr(fake, name))
    monkeypatch.setattr(runner_module.tmux, "available", lambda: True)
    return fake


def runner(database, probe) -> Runner:
    return Runner(database, lambda deps: bootstrap(database, dependencies=deps), probe=probe, poll_s=0.001)


def add(database, project, **kw) -> int:
    with database.session() as db:
        t = Task(
            title="T",
            prompt=kw.pop("prompt", "- fix it"),
            project_dir=str(project),
            status=kw.pop("status", "queued"),
            mode="auto",
            created_at=clock.now(),
            updated_at=clock.now(),
            cli=kw.pop("cli", "claude"),
            **kw,
        )
        db.add(t)
        db.flush()
        return t.id


@pytest.fixture
def repo(tmp_path):
    return git_repo(tmp_path / "repo")


def test_the_run_ends_with_its_turn(database, repo, terminal):
    # Starts idle (no answer yet), works, stops on a question, works again, then is idle twice: over.
    probe = Probe([
        None,
        Turn("idle", 0),
        Turn("running", 1),
        Turn("waiting", 2),
        Turn("running", 3),
        Turn("idle", 4),
        Turn("idle", 4),
    ])  # fmt: skip
    tid = add(database, repo)
    assert runner(database, probe).step() == 1
    done = wait_done(database, tid)
    assert (done.status, done.exit_code, done.pid) == ("done", 0, None)
    assert done.result.startswith("All done.")
    assert done.result.rstrip().endswith("Worktree removed.")
    name, argv, cwd, env, keep_dead = terminal.started[0]
    assert name == f"charles-run-{tid}"
    assert argv[:5] == ["claude", "--permission-mode", "auto", "--session-id", argv[4]]
    assert argv[-2:] == ["--", "- fix it"]  # interactive: no -p
    assert "--allowedTools" in argv
    assert (cwd, env, keep_dead) == (
        done.worktree_path,
        {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", launcher.RUN_ENV: str(tid)},
        True,
    )
    assert terminal.closed == [name]
    assert probe.asked[0] == (tid, 900)
    assert probe.since[0] <= clock.as_utc(done.finished_at)  # the answer is read from this run on
    assert done.pid is None
    with database.session() as db:
        assert db.get(Task, tid).session_id is not None


def test_one_idle_check_is_not_enough(database, repo, terminal):
    probe = Probe([Turn("running", 1), Turn("idle", 2), Turn("running", 3), Turn("idle", 4)])
    tid = add(database, repo)
    runner(database, probe).step()
    assert wait_done(database, tid).status == "done"
    assert len(probe.asked) >= 5


def test_a_session_stuck_on_an_error_fails_the_run_with_its_screen(database, repo, terminal, monkeypatch):
    monkeypatch.setattr(runner_module, "ERROR_CHECKS", 3)
    terminal.shown = "working\n\nError: Retry failed after 3 attempts: fetch failed\n"
    tid = add(database, repo, cli="pi")
    runner(database, Probe([Turn("running", 1), Turn("error", 2), Turn("running", 3), Turn("error", 4)])).step()
    done = wait_done(database, tid)
    assert (done.status, done.exit_code) == ("failed", 1)
    assert done.result.startswith("The agent stopped on an error. Its terminal showed:\n\nworking\nError: Retry failed")
    assert terminal.closed == [f"charles-run-{tid}"]


def test_a_run_past_its_longest_time_fails_with_its_screen(database, repo, terminal, monkeypatch):
    start = clock.now()
    times = iter([start, start + timedelta(minutes=4)])
    monkeypatch.setattr(runner_module, "now", lambda: next(times, start + timedelta(minutes=5)))
    terminal.shown = "working\n\n$ glab api merge_requests\n"
    tid = add(database, repo, cli="pi", max_run_minutes=5)
    runner(database, Probe([Turn("running", 1)])).step()
    done = wait_done(database, tid)
    assert (done.status, done.exit_code) == ("failed", 1)
    assert done.result.startswith(
        "The run took longer than its 5 minutes, so Charles closed it. Its terminal showed:\n\nworking\n$ glab api"
    )
    assert terminal.closed == [f"charles-run-{tid}"]


def test_a_run_whose_turn_is_over_when_the_mac_wakes_past_its_time_is_done(database, repo, terminal, monkeypatch):
    start = clock.now()
    times = iter([start])
    monkeypatch.setattr(runner_module, "now", lambda: next(times, start + timedelta(minutes=40)))
    tid = add(database, repo, cli="pi", max_run_minutes=20)
    runner(database, Probe([Turn("idle", 4)])).step()
    done = wait_done(database, tid)
    assert (done.status, done.exit_code) == ("done", 0)
    assert done.result.startswith("All done.")


def test_a_new_session_first_seen_after_its_turn_ended_ends_the_run(database, repo, terminal):
    # Seen only once the agent answered (the Mac asleep, the sessions read late): its requests count from none.
    tid = add(database, repo, cli="pi")
    runner(database, Probe([None, Turn("idle", 4)])).step()
    assert wait_done(database, tid).status == "done"


def test_a_resumed_session_counts_from_when_it_was_first_seen(database, repo, terminal):
    tid = add(database, repo, resume_external_id="sess-1")
    probe = Probe([Turn("idle", 5), Turn("idle", 5), Turn("idle", 5), Turn("running", 5), Turn("idle", 6)])
    runner(database, probe).step()
    assert wait_done(database, tid).status == "done"
    assert len(probe.asked) >= 6  # its earlier requests never ended it


def test_an_error_screen_that_cannot_be_read(database, repo, terminal, monkeypatch):
    monkeypatch.setattr(runner_module, "ERROR_CHECKS", 1)

    def unreadable(_name):
        raise tmux.TerminalError("gone")

    monkeypatch.setattr(runner_module.tmux, "screen", unreadable)
    tid = add(database, repo, cli="pi")
    runner(database, Probe([Turn("error", 1)])).step()
    assert wait_done(database, tid).result.startswith("The agent stopped on an error. Its terminal showed:")


def test_a_resumed_run_resumes_its_session_in_the_terminal(database, repo, terminal):
    tid = add(database, repo, resume_external_id="sess-1")
    runner(database, Probe([Turn("running", 5), Turn("idle", 6)])).step()
    assert wait_done(database, tid).status == "done"
    argv = terminal.started[0][1]
    assert argv[:5] == ["claude", "--permission-mode", "auto", "--resume", "sess-1"]


def test_a_resumed_opencode_run_has_its_prompt_typed_once_the_tui_is_ready(database, repo, terminal, monkeypatch):
    screens, typed = iter(["", "loading", "Build  ctrl+p commands"]), []
    monkeypatch.setattr(runner_module.tmux, "screen", lambda _name: next(screens))
    monkeypatch.setattr(runner_module.tmux, "send_text", lambda name, text: typed.append((name, text)))
    tid = add(database, repo, cli="opencode", resume_external_id="ses_1", prompt="go on")
    runner(database, Probe([Turn("idle", 5), Turn("running", 5), Turn("idle", 6)])).step()
    assert wait_done(database, tid).status == "done"
    assert terminal.started[0][1] == ["opencode", "--session=ses_1"]
    assert typed == [(f"charles-run-{tid}", "go on")]


@pytest.mark.parametrize("broken", ["screen", "send_text"])
def test_a_terminal_gone_before_its_prompt_is_typed(database, repo, terminal, monkeypatch, broken):
    def gone(*_a):
        raise tmux.TerminalError("no such session")

    monkeypatch.setattr(runner_module.tmux, "screen", lambda _name: "ctrl+p")
    monkeypatch.setattr(runner_module.tmux, "send_text", lambda *_a: None)
    monkeypatch.setattr(runner_module.tmux, broken, gone)
    tid = add(database, repo, cli="opencode", resume_external_id="ses_1")
    terminal_done = Probe([None, Turn("running", 1), Turn("idle", 2), Turn("idle", 2)])
    runner(database, terminal_done).step()
    assert wait_done(database, tid).status == "done"


def test_a_tui_never_ready_is_typed_into_anyway(database, repo, terminal, monkeypatch):
    typed = []
    monkeypatch.setattr(runner_module, "READY_S", 0.01)
    monkeypatch.setattr(runner_module.tmux, "screen", lambda _name: "")
    monkeypatch.setattr(runner_module.tmux, "send_text", lambda name, text: typed.append(text))
    tid = add(database, repo, cli="opencode", resume_external_id="ses_1", prompt="go on")
    runner(database, Probe([Turn("running", 1), Turn("idle", 2)])).step()
    assert wait_done(database, tid).status == "done"
    assert typed == ["go on"]


def test_a_claude_run_trusts_its_repository_first(database, repo, terminal, claude_config):
    tid = add(database, repo)
    runner(database, Probe([Turn("running", 1), Turn("idle", 2)])).step()
    assert wait_done(database, tid).status == "done"
    trusted = json.loads(claude_config.read_text())["projects"]
    assert trusted == {str(repo.resolve()): {"hasTrustDialogAccepted": True}}  # the repository, not the worktree


def test_a_cli_asking_to_trust_its_folder_fails_the_run(database, repo, terminal):
    terminal.shown = " Quick safety check\n > No, exit\n   Yes, I trust this folder\n Enter to confirm"
    tid = add(database, repo)
    runner(database, Probe([Turn("running", 0, started=False)])).step()  # recorded by Charles, never started
    done = wait_done(database, tid)
    assert (done.status, done.exit_code) == ("failed", 1)
    assert done.result.startswith("Claude Code asks whether to trust the run's folder.")
    assert terminal.closed == [f"charles-run-{tid}"]


def test_a_session_that_never_starts_fails_the_run_with_its_screen(database, repo, terminal, monkeypatch):
    monkeypatch.setattr(runner_module, "STARTUP_S", 0.0)
    terminal.shown = "\n".join(f"line {i}" for i in range(20))
    tid = add(database, repo, cli="pi")
    runner(database, Probe([None])).step()
    done = wait_done(database, tid)
    assert done.status == "failed"
    assert done.result.startswith("The CLI did not start its session in 0 minutes. Its terminal showed:\n\nline 5\n")
    assert "line 4\n" not in done.result
    assert "line 19" in done.result


def test_a_terminal_unreadable_while_its_session_is_unknown(database, repo, terminal, monkeypatch):
    def gone(_name):
        raise tmux.TerminalError("no such session")

    monkeypatch.setattr(runner_module.tmux, "screen", gone)
    tid = add(database, repo)
    probe = Probe([None, None], answer=None)
    probe.on_end = lambda: terminal.panes.pop(f"charles-run-{tid}", None)
    runner(database, probe).step()
    assert wait_done(database, tid).result.startswith(CLOSED)


def test_a_started_session_is_not_checked_for_a_blocking_screen(database, repo, terminal):
    terminal.shown = "Yes, I trust this folder"  # in the agent's own output, say
    tid = add(database, repo)
    runner(database, Probe([Turn("running", 1), Turn("idle", 2)])).step()
    assert wait_done(database, tid).status == "done"


def test_a_cli_that_exits_by_itself(database, repo, terminal):
    tid = add(database, repo)
    probe = Probe([Turn("running", 1)], answer="Crashed halfway.")
    probe.on_end = lambda: terminal.exit(f"charles-run-{tid}", 3)
    runner(database, probe).step()
    done = wait_done(database, tid)
    assert (done.status, done.exit_code) == ("failed", 3)
    assert done.result.startswith("Crashed halfway.")
    assert terminal.closed == [f"charles-run-{tid}"]


def test_a_cli_that_exits_cleanly_without_a_status(database, repo, terminal):
    tid = add(database, repo)
    probe = Probe([Turn("running", 1)])
    probe.on_end = lambda: terminal.exit(f"charles-run-{tid}", None)
    runner(database, probe).step()
    assert wait_done(database, tid).status == "done"


@pytest.mark.parametrize(("answer", "status", "result"), [("Halfway.", "done", "Halfway."), (None, "failed", CLOSED)])
def test_a_session_closed_from_elsewhere(database, repo, terminal, answer, status, result):
    tid = add(database, repo)
    probe = Probe([Turn("waiting", 1)], answer=answer)
    probe.on_end = lambda: terminal.panes.pop(f"charles-run-{tid}", None)
    runner(database, probe).step()
    done = wait_done(database, tid)
    assert done.status == status
    assert done.result.startswith(result)
    assert terminal.closed == []


def test_a_terminal_that_cannot_start(database, repo, terminal):
    terminal.fail = "tmux is not installed"
    tid = add(database, repo)
    runner(database, Probe([None])).step()
    failed = get(database, tid)
    assert (failed.status, failed.result) == ("failed", "tmux is not installed")


def test_a_cli_charles_cannot_start_in_a_terminal(database, repo, terminal, monkeypatch):
    tid = add(database, repo, cli="nope")
    runner(database, Probe([None])).step()
    assert get(database, tid).result == "Charles cannot start 'nope'"


def test_losing_track_of_the_terminal_still_ends_the_run(database, repo, terminal, monkeypatch):
    def broken(_name):
        raise RuntimeError("tmux vanished")

    monkeypatch.setattr(runner_module.tmux, "pane", broken)
    tid = add(database, repo)
    runner(database, Probe([None])).step()
    done = wait_done(database, tid)
    assert (done.status, done.exit_code) == ("failed", 1)
    assert done.result.startswith("Charles lost track of the run's session")


def test_a_terminal_never_saved_as_running_is_closed(database, repo, terminal, monkeypatch):
    def broken(self, **kw):
        raise RuntimeError("database gone")

    monkeypatch.setattr(Task, "start", broken)
    tid = add(database, repo)
    run = runner(database, Probe([None]))
    with pytest.raises(RuntimeError, match="database gone"):
        run.step()
    assert terminal.closed == [f"charles-run-{tid}"]
    assert run._processes == {}
    assert get(database, tid).status == "queued"


def test_a_terminal_whose_watcher_cannot_start_is_closed(database, repo, terminal, monkeypatch):
    class Thread(threading.Thread):
        def start(self):
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(runner_module.threading, "Thread", Thread)
    tid = add(database, repo)
    runner(database, Probe([None])).step()
    assert terminal.closed == [f"charles-run-{tid}"]
    assert get(database, tid).status == "failed"


class TestAdopt:
    def running(self, database, repo, **kw) -> Task:
        tid = add(database, repo, status="running", **kw)
        return get(database, tid)

    def test_a_run_whose_terminal_outlived_charles_is_followed_again(self, database, repo, terminal):
        claimed = datetime(2026, 11, 24, 13, 51, tzinfo=UTC)
        task = self.running(database, repo, pid=900, worktree_path=str(repo), claimed_at=claimed)
        terminal.panes[f"charles-run-{task.id}"] = tmux.Pane(
            f"charles-run-{task.id}", 900, dead=False, exit_status=None
        )
        probe = Probe([Turn("running", 1), Turn("idle", 2)])
        run = runner(database, probe)
        assert run.reconcile_orphans() == 0
        done = wait_done(database, task.id)
        assert (done.status, done.result) == ("done", "All done.")  # the project folder itself is never removed
        assert probe.since == [claimed]  # its answer is read from when it was claimed on

    def test_its_longest_time_counts_from_when_it_was_claimed(self, database, repo, terminal):
        claimed = clock.now() - timedelta(hours=2)
        task = self.running(database, repo, pid=900, worktree_path=str(repo), claimed_at=claimed, max_run_minutes=60)
        terminal.panes[f"charles-run-{task.id}"] = tmux.Pane(
            f"charles-run-{task.id}", 900, dead=False, exit_status=None
        )
        runner(database, Probe([Turn("running", 1)])).reconcile_orphans()
        done = wait_done(database, task.id)
        assert (done.status, done.exit_code) == ("failed", 1)
        assert done.result.startswith("The run took longer than its 60 minutes")

    def test_nothing_to_follow(self, database, repo, terminal):
        task = self.running(database, repo, pid=900, worktree_path=str(repo))
        assert not runner(database, Probe([None])).adopt(task)  # no such tmux session
        assert not runner(database, Probe([None])).adopt(self.running(database, repo, worktree_path=str(repo)))
        assert not runner(database, Probe([None])).adopt(self.running(database, repo, pid=1))

    def test_a_watcher_that_cannot_start(self, database, repo, terminal, monkeypatch):
        task = self.running(database, repo, pid=900, worktree_path=str(repo))
        terminal.panes[f"charles-run-{task.id}"] = tmux.Pane(
            f"charles-run-{task.id}", 900, dead=False, exit_status=None
        )

        class Thread(threading.Thread):
            def start(self):
                raise RuntimeError("can't start new thread")

        monkeypatch.setattr(runner_module.threading, "Thread", Thread)
        assert not runner(database, Probe([None])).adopt(task)


def test_polls_wait_between_checks(database, repo, terminal, monkeypatch):
    sleeps = []
    monkeypatch.setattr(runner_module, "time", SimpleNamespace(sleep=sleeps.append, monotonic=lambda: 0.0))
    tid = add(database, repo)
    runner(database, Probe([Turn("running", 1), Turn("idle", 2)])).step()
    wait_done(database, tid)
    assert sleeps
    assert set(sleeps) == {0.001}


CODEX_LIMIT = "Error: Codex error: The usage limit has been reached"


def test_a_session_stuck_on_its_usage_limit_says_so_without_the_screen(database, repo, terminal, monkeypatch):
    monkeypatch.setattr(runner_module, "ERROR_CHECKS", 1)
    terminal.shown = f"working\n────────\n {CODEX_LIMIT}\n If this looks like a pi bug, use /bug\n────────\n"
    tid = add(database, repo, cli="pi")
    runner(database, Probe([Turn("error", 1)])).step()
    done = wait_done(database, tid)
    assert done.status == "failed"
    assert done.result.startswith(f"pi hit its usage limit, so the run stopped: {CODEX_LIMIT}\n")
    assert "working" not in done.result


def test_a_session_that_never_starts_on_its_usage_limit_says_so(database, repo, terminal, monkeypatch):
    monkeypatch.setattr(runner_module, "STARTUP_S", 0.0)
    terminal.shown = f"booting\n{CODEX_LIMIT}"
    tid = add(database, repo, cli="pi")
    runner(database, Probe([None])).step()
    assert wait_done(database, tid).result.startswith(f"pi hit its usage limit, so the run stopped: {CODEX_LIMIT}")


@pytest.mark.parametrize(
    ("shown", "result"),
    [
        (
            "You've hit your usage limit. Try again at 3:05 PM.",
            "claude hit its usage limit, so the run stopped: You've",
        ),
        ("Segmentation fault", "Worktree removed."),
    ],
)
def test_a_cli_that_exits_with_no_answer(database, repo, terminal, shown, result):
    terminal.shown = shown
    tid = add(database, repo)
    probe = Probe([Turn("running", 1)], answer=None)
    probe.on_end = lambda: terminal.exit(f"charles-run-{tid}", 1)
    runner(database, probe).step()
    done = wait_done(database, tid)
    assert (done.status, done.exit_code) == ("failed", 1)
    assert done.result.startswith(result)
