"""Tasks command handlers, with an in-memory repository and launcher."""

from dataclasses import replace
from datetime import UTC
from datetime import datetime

import pytest

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.modules.tasks.domain.commands import FinishRun
from charles.modules.tasks.domain.commands import MarkRunClean
from charles.modules.tasks.domain.commands import NoteRun
from charles.modules.tasks.domain.commands import QueueRun
from charles.modules.tasks.domain.commands import ReconcileOrphans
from charles.modules.tasks.domain.commands import StartQueuedRuns
from charles.modules.tasks.domain.events import RunFinished
from charles.modules.tasks.domain.events import RunStarted
from charles.modules.tasks.domain.model import Launch
from charles.modules.tasks.domain.model import LaunchError
from charles.modules.tasks.domain.model import Leftover
from charles.modules.tasks.domain.model import RunContext
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service.handlers.command_handlers import ORPHANED
from charles.modules.tasks.service.handlers.command_handlers import finish_run
from charles.modules.tasks.service.handlers.command_handlers import mark_run_clean
from charles.modules.tasks.service.handlers.command_handlers import note_run
from charles.modules.tasks.service.handlers.command_handlers import queue_run
from charles.modules.tasks.service.handlers.command_handlers import reconcile_orphans
from charles.modules.tasks.service.handlers.command_handlers import start_queued_runs
from tests.utils.fakes import FakeUnitOfWork

T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


class InMemoryRuns:
    """The repository's interface over a dict; ``add`` assigns the next id, like a flush."""

    def __init__(self, *runs: Task) -> None:
        self.seen: dict[int, Task] = {}
        self.stored: dict[int, Task] = {}
        self.sessions: dict[int, str] = {}  # agent session id -> CLI session id
        self.in_use: set[str] = set()  # worktrees an active proposal still needs
        for run in runs:
            self.add(run)

    def _track(self, task: Task) -> Task:
        self.seen[id(task)] = task
        return task

    def add(self, task: Task) -> None:
        task.id = len(self.stored) + 1
        self.stored[task.id] = task
        self._track(task)

    def get_by_id(self, run_id: int) -> Task | None:
        task = self.stored.get(run_id)
        return None if task is None else self._track(task)

    def running(self) -> list[Task]:
        return [self._track(t) for t in self.stored.values() if t.status == "running"]

    def queued(self) -> list[Task]:
        queued = [t for t in self.stored.values() if t.status == "queued"]
        return [self._track(t) for t in sorted(queued, key=lambda t: t.created_at)]

    def session_external_ids(self, session_ids) -> set[str]:
        return {self.sessions[i] for i in session_ids}

    def workdir_in_use(self, workdir) -> bool:
        return workdir in self.in_use


class Launcher:
    """Records launches and watches; ``fail`` maps a run title to the reason it cannot start."""

    def __init__(self, uow, fail=None, session=True) -> None:
        self.uow, self.fail, self.session = uow, fail or {}, session
        self.watched: list[tuple[int, str, Launch, int]] = []

    def launch(self, task: Task) -> Launch:
        if task.title in self.fail:
            raise LaunchError(self.fail[task.title])
        return Launch(
            pid=40 + task.id, workdir=f"/work/wt-{task.id}", session_external_id="sid" if self.session else None
        )

    def watch(self, run_id: int, project_dir: str, launch: Launch) -> None:
        self.watched.append((run_id, project_dir, launch, self.uow.committed))  # commits so far, at watch time

    def adopt(self, task: Task) -> bool:
        return False


def ended(uow) -> list[tuple[int, str | None, bool, bool]]:
    """``(run, output, ok, hand back)`` of the ``RunFinished`` events raised so far (what proposals get)."""
    return [(e.run_id, e.output, e.ok, e.hand_back) for e in uow.collect_new_events() if isinstance(e, RunFinished)]


def run(title="T", status="queued", minute=0, **kw) -> Task:
    at = T0.replace(minute=minute)
    return Task(title=title, prompt="p", project_dir="/work", status=status, created_at=at, updated_at=at, **kw)


def uow_of(repository) -> FakeUnitOfWork:
    return FakeUnitOfWork(repository)


class TestQueueRun:
    def body(self, **over) -> QueueRun:
        fields = {"title": "Fix", "prompt": "fix it", "project_dir": "/work/app", "cli": "claude"}
        return QueueRun(**(fields | {"context": RunContext(workspace_folders=("/work",))} | over))

    def test_queues_what_the_caller_resolved(self):
        uow = uow_of(InMemoryRuns())
        body = self.body(source_item_id=5, model=" opus ", effort="high", allowed_tools=("Read",), agent_id=3)
        run_id = queue_run(replace(body, prompt_id=1, prompt_version=2), uow)
        task = uow.repository.stored[run_id]
        assert (task.status, task.model, task.effort, task.allowed_tools) == ("queued", "opus", "high", ["Read"])
        assert (task.agent_id, task.source_item_id, task.prompt_id, task.prompt_version) == (3, 5, 1, 2)
        assert uow.committed == 1

    @pytest.mark.parametrize(
        "over",
        [
            {"effort": "nope"},
            {"cli": "nope"},
            {"context": RunContext(workspace_folders=())},
            {"project_dir": "/elsewhere"},
        ],
    )
    def test_refused_and_nothing_stored(self, over):
        uow = uow_of(InMemoryRuns())
        with pytest.raises(DomainValidationError):
            queue_run(self.body(**over), uow)
        assert (uow.repository.stored, uow.committed) == ({}, 0)


class TestStartQueuedRuns:
    def test_starts_oldest_first_within_capacity_and_watches_after_the_commit(self):
        repository = InMemoryRuns(run("late", minute=5), run("early", minute=1), run("busy", status="running"))
        uow = uow_of(repository)
        launcher = Launcher(uow)
        assert start_queued_runs(StartQueuedRuns(limit=2), uow, launcher) == 1
        early = repository.stored[2]
        assert (early.status, early.pid, early.worktree_path) == ("running", 42, "/work/wt-2")
        assert repository.stored[1].status == "queued"  # no room left
        assert [(w[0], w[1], w[3]) for w in launcher.watched] == [(2, "/work", 1)]  # committed, then watched
        assert uow.committed == 1
        assert uow.collect_new_events() == [
            RunStarted(run_id=2, cli=None, session_external_id="sid", workdir="/work/wt-2", title="early")
        ]

    def test_a_run_that_cannot_start_counts_and_goes_back_to_its_proposal(self):
        repository = InMemoryRuns(run("broken"), run("fine", minute=1))
        uow = uow_of(repository)
        launcher = Launcher(uow, fail={"broken": "Charles cannot start 'x'"}, session=False)
        assert start_queued_runs(StartQueuedRuns(limit=1), uow, launcher) == 1  # the failure took the slot
        broken = repository.stored[1]
        assert (broken.status, broken.result) == ("failed", "Charles cannot start 'x'")
        assert ended(uow) == [(1, "Charles cannot start 'x'", False, True)]
        assert repository.stored[2].status == "queued"
        assert launcher.watched == []
        assert start_queued_runs(StartQueuedRuns(limit=1), uow, launcher) == 1
        assert repository.stored[2].session_id is None  # its CLI was given no session id

    def test_each_run_is_watched_on_its_own_and_one_that_cannot_be_followed_fails(self):
        repository = InMemoryRuns(run("a"), run("b", minute=1), run("c", minute=2))
        uow = uow_of(repository)

        class Unwatchable(Launcher):
            def watch(self, run_id, project_dir, launch):
                if run_id != 2:
                    super().watch(run_id, project_dir, launch)
                    return
                raise RuntimeError("can't start new thread")

        launcher = Unwatchable(uow)
        assert start_queued_runs(StartQueuedRuns(limit=5), uow, launcher) == 3
        assert [w[0] for w in launcher.watched] == [1, 3]  # the failure skipped no other run
        reason = "Charles could not follow the run's process (pid 42), so it stopped it."
        lost = repository.stored[2]
        assert (lost.status, lost.pid, lost.result) == ("failed", None, reason)
        assert ended(uow) == [(2, reason, False, True)]  # its proposal goes back to the user
        assert [repository.stored[i].status for i in (1, 3)] == ["running", "running"]
        assert uow.committed == 2

    def test_a_run_stopped_before_it_could_be_failed_is_left_alone(self):
        repository = InMemoryRuns(run("a"))
        uow = uow_of(repository)

        class StoppedMeanwhile(Launcher):
            def watch(self, run_id, project_dir, launch):
                repository.stored[run_id].status = "failed"  # the user stopped it
                raise RuntimeError("can't start new thread")

        assert start_queued_runs(StartQueuedRuns(limit=5), uow, StoppedMeanwhile(uow)) == 1
        assert (repository.stored[1].result, ended(uow), uow.committed) == (None, [], 2)

    def test_a_resume_waits_for_its_session(self):
        repository = InMemoryRuns(run("resume", resume_external_id="s1"), run("plain", minute=1))
        holder = run("holder", status="running", session_id=7)
        repository.add(holder)
        repository.sessions[7] = "s1"
        uow = uow_of(repository)
        assert start_queued_runs(StartQueuedRuns(limit=5), uow, Launcher(uow)) == 1
        assert [t.status for t in repository.stored.values()] == ["queued", "running", "running"]


class TestFinishRun:
    def test_records_the_end_of_a_running_run_with_its_proposal(self):
        repository = InMemoryRuns(run(status="running", pid=5), run(status="running", pid=6))
        repository.stored[2].proposal_id = 4
        uow = uow_of(repository)
        finish_run(FinishRun(run_id=1, exit_code=0, output="all good", note="Worktree removed."), uow)
        finish_run(FinishRun(run_id=2, exit_code=1, output="broke"), uow)
        task = repository.stored[1]
        assert (task.status, task.exit_code, task.pid, task.result) == (
            "done",
            0,
            None,
            "all good\n\nWorktree removed.",
        )
        assert (repository.stored[2].status, repository.stored[2].result) == ("failed", "broke")
        assert uow.committed == 2
        assert uow.collect_new_events() == [  # the output goes to the proposal, without the note
            RunFinished(run_id=1, ok=True, output="all good"),
            RunFinished(run_id=2, ok=False, proposal_id=4, output="broke"),
        ]

    def test_ignores_a_run_gone_or_no_longer_running(self):
        repository = InMemoryRuns(run(status="failed"))
        uow = uow_of(repository)
        finish_run(FinishRun(run_id=1, exit_code=0, output="late"), uow)
        finish_run(FinishRun(run_id=9, exit_code=0, output="gone"), uow)
        assert (repository.stored[1].status, repository.stored[1].exit_code, uow.committed) == ("failed", None, 0)
        assert ended(uow) == []


class Leftovers(Launcher):
    """Processes still alive by pid, and the worktrees handed over to be released."""

    def __init__(self, uow, alive=()) -> None:
        super().__init__(uow)
        self.alive = set(alive)
        self.released: list[tuple[list[Leftover], int]] = []

    def still_running(self, pid: int, cli: str | None) -> bool:
        return pid in self.alive

    def release_later(self, leftovers: list[Leftover]) -> None:
        self.released.append((leftovers, self.uow.committed))  # commits so far, at release time


def test_reconcile_orphans_fails_the_runs_left_running_and_cleans_up_after_them():
    repository = InMemoryRuns(
        run("gone", status="running", pid=5, worktree_path="/work/wt-1"),
        run("alive", status="running", pid=6, worktree_path="/work/wt-2"),
        run("needed", status="running", pid=7, worktree_path="/work/wt-3"),
        run("no worktree", status="running"),
        run("alive, for a proposal", status="running", pid=8, worktree_path="/work/wt-5", proposal_id=3),
        run(status="done", worktree_path="/work/wt-6"),
    )
    repository.in_use.add("/work/wt-3")
    uow = uow_of(repository)
    launcher = Leftovers(uow, alive={6, 8})
    assert reconcile_orphans(ReconcileOrphans(), uow, launcher) == 5
    # Once committed, and nothing else to free; the note comes later (NoteRun).
    assert launcher.released == [([Leftover(run_id=1, workdir="/work/wt-1", project_dir="/work")], 1)]
    still = f"{ORPHANED}; its process (pid 6) is still running, no longer followed"
    assert [(t.status, t.result, t.pid) for t in repository.stored.values()][:5] == [
        ("failed", ORPHANED, None),
        ("failed", still, None),
        ("failed", ORPHANED, None),
        ("failed", ORPHANED, None),
        (
            "failed",
            (
                f"{ORPHANED}; its process (pid 8) is still running, no longer followed. Its proposal stays with that "
                "process, so no answer resumes the session next to it: once the process is done, mark the proposal "
                "resolved in Needs you."
            ),
            None,
        ),
    ]
    # A live process keeps its proposal: handing it back would let an answer resume the session beside it.
    assert [(run_id, back) for run_id, _, _, back in ended(uow)] == [
        (1, True),
        (2, False),
        (3, True),
        (4, True),
        (5, False),
    ]
    assert uow.committed == 1


def test_reconcile_orphans_follows_again_the_runs_whose_terminal_outlived_charles():
    repository = InMemoryRuns(
        run("in tmux", status="running", pid=5, worktree_path="/work/wt-1"),
        run("gone", status="running", pid=6, worktree_path="/work/wt-2"),
    )
    uow = uow_of(repository)

    class Terminals(Leftovers):
        def adopt(self, task: Task) -> bool:
            return task.title == "in tmux"

    launcher = Terminals(uow)
    assert reconcile_orphans(ReconcileOrphans(), uow, launcher) == 1
    assert [(t.status, t.pid) for t in repository.stored.values()] == [("running", 5), ("failed", None)]
    assert [run_id for run_id, *_ in ended(uow)] == [2]


def test_reconcile_orphans_with_nothing_to_release():
    uow = uow_of(InMemoryRuns(run(status="running")))
    launcher = Leftovers(uow)
    assert reconcile_orphans(ReconcileOrphans(), uow, launcher) == 1
    assert launcher.released == []


def test_note_run_adds_after_the_result_of_an_ended_run_only():
    repository = InMemoryRuns(
        run(status="failed", result="Charles restarted"), run(status="done"), run(status="running", result="x")
    )
    uow = uow_of(repository)
    for run_id in (1, 2, 3, 9):
        note_run(NoteRun(run_id=run_id, note="Worktree removed."), uow)
    assert [t.result for t in repository.stored.values()] == [
        "Charles restarted\n\nWorktree removed.",
        "Worktree removed.",
        "x",  # still running: its end will say what became of the worktree
    ]
    assert uow.committed == 2


SHA = "0123456789abcdef0123456789abcdef01234567"


def test_mark_run_clean_records_the_reviewed_head_while_the_run_works():
    repository = InMemoryRuns(run(status="running"), run(status="done"))
    uow = uow_of(repository)
    mark_run_clean(MarkRunClean(run_id=1, sha=f" {SHA.upper()} "), uow)
    assert repository.stored[1].clean_sha == SHA  # trimmed, lowercase as the hosts write it
    assert uow.committed == 1
    with pytest.raises(InvalidOperationError):
        mark_run_clean(MarkRunClean(run_id=2, sha=SHA), uow)  # ended: a verdict comes before the end
    with pytest.raises(DomainValidationError):
        mark_run_clean(MarkRunClean(run_id=1, sha="0123abc"), uow)  # a short id could name another commit
    with pytest.raises(NotFoundError):
        mark_run_clean(MarkRunClean(run_id=9, sha=SHA), uow)
    assert repository.stored[2].clean_sha is None
