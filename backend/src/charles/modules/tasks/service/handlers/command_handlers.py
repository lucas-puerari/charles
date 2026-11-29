"""Tasks command handlers.

Starting runs: in one transaction, each run's process is started (``run_launcher``) and the run marked running
(``sessions`` records its agent session from ``RunStarted``); the transaction is committed, and only then are the
processes watched, so a watcher never reads a run that is still queued. Each is watched on its own; a run whose
process cannot be followed (the launcher stops it) fails in a second transaction. A run that ends (``FinishRun``),
cannot start, cannot be followed or is orphaned raises ``RunFinished``: the proposal it continued gets its outcome
once this is committed.
"""

import logging

from charles.core.clock import now
from charles.core.exceptions import NotFoundError
from charles.core.registry import command_handler
from charles.integrations.agent_cli.rules import AGENT_CLI_RULES
from charles.modules.tasks.domain.commands import FinishRun
from charles.modules.tasks.domain.commands import MarkRunClean
from charles.modules.tasks.domain.commands import NoteRun
from charles.modules.tasks.domain.commands import QueueRun
from charles.modules.tasks.domain.commands import ReconcileOrphans
from charles.modules.tasks.domain.commands import StartQueuedRuns
from charles.modules.tasks.domain.model import Busy
from charles.modules.tasks.domain.model import Launch
from charles.modules.tasks.domain.model import LaunchError
from charles.modules.tasks.domain.model import Leftover
from charles.modules.tasks.domain.model import RunLauncher
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service.unit_of_work import TasksUnitOfWork

log = logging.getLogger(__name__)

ORPHANED = "Charles restarted while the session was running"
# Nothing hands that proposal back by itself (nobody follows the pid anymore): the user closes it.
KEPT_PROPOSAL = (
    ". Its proposal stays with that process, so no answer resumes the session next to it: once the process is done,"
    " mark the proposal resolved in Needs you."
)


@command_handler(QueueRun)
def queue_run(cmd: QueueRun, tasks_uow: TasksUnitOfWork) -> int | None:
    """Queue a run and return its id.

    ``DomainValidationError`` for a CLI, model or effort it cannot take, or a project outside the workspace.
    """
    with tasks_uow:
        task = Task.queue(
            title=cmd.title,
            prompt=cmd.prompt,
            project_dir=cmd.project_dir,
            cli=cmd.cli,
            model=AGENT_CLI_RULES.clean_model(cmd.model),
            effort=AGENT_CLI_RULES.clean_effort(cmd.cli, cmd.effort),
            allowed_tools=cmd.allowed_tools,
            agent_id=cmd.agent_id,
            schedule_id=None,
            source_item_id=cmd.source_item_id,
            prompt_id=cmd.prompt_id,
            prompt_version=cmd.prompt_version,
            at=now(),
            context=cmd.context,
            rules=AGENT_CLI_RULES,
        )
        tasks_uow.repository.add(task)
        tasks_uow.commit()
        return task.id


@command_handler(StartQueuedRuns)
def start_queued_runs(
    cmd: StartQueuedRuns,
    tasks_uow: TasksUnitOfWork,
    run_launcher: RunLauncher,
) -> int:
    """Start queued runs, oldest first, while capacity allows; returns how many started (or failed to).

    Their processes are watched once the transaction is committed: one that exits at once must find its run running.
    """
    launched: list[tuple[int, str, Launch]] = []
    with tasks_uow:
        repository = tasks_uow.repository
        running = repository.running()
        free = cmd.limit - len(running)
        queue = repository.queued()
        busy = Busy.of(
            running, repository.session_external_ids(t.session_id for t in running if t.session_id is not None)
        )
        started = 0
        for task in queue:
            if started >= free:
                break
            if busy.holds(task):
                continue
            launch = _start(task, run_launcher)
            if launch is not None:
                assert task.id is not None  # ruff: ignore[assert] - a queued run was loaded from the database
                launched.append((task.id, task.project_dir, launch))
            started += 1
            busy.add(task)
        tasks_uow.commit()
    unfollowed: dict[int, str] = {}
    for run_id, project_dir, launch in launched:  # each on its own: one that cannot be followed stops no other
        try:
            run_launcher.watch(run_id, project_dir, launch)
        except Exception:
            log.exception("run %s: its process cannot be followed", run_id)
            unfollowed[run_id] = f"Charles could not follow the run's process (pid {launch.pid}), so it stopped it."
    if unfollowed:
        _end_unfollowed(unfollowed, tasks_uow)
    return started


def _end_unfollowed(reasons: dict[int, str], tasks_uow: TasksUnitOfWork) -> None:
    """Fail the runs whose processes could not be followed (``watch`` stopped them), with the reason as result."""
    with tasks_uow:
        for run_id, reason in reasons.items():
            task = tasks_uow.repository.get_by_id(run_id)
            if task is None or task.status != "running":
                continue  # stopped or deleted meanwhile
            task.orphan(reason, now())
        tasks_uow.commit()


def _start(task: Task, run_launcher: RunLauncher) -> Launch | None:
    """Start the run's process and mark it running; ``None`` when it could not start (the run failed)."""
    try:
        launch = run_launcher.launch(task)
    except LaunchError as exc:
        task.fail_to_start(str(exc), now())
        return None
    task.start(pid=launch.pid, workdir=launch.workdir, session_external_id=launch.session_external_id, at=now())
    return launch


@command_handler(FinishRun)
def finish_run(cmd: FinishRun, tasks_uow: TasksUnitOfWork) -> None:
    """Record how the run's process ended, unless the run is gone or was stopped meanwhile.

    Its output goes to the proposal it continued (``RunFinished``), once this is committed.
    """
    with tasks_uow:
        task = tasks_uow.repository.get_by_id(cmd.run_id)
        if task is None or task.status != "running":
            return
        task.finish(exit_code=cmd.exit_code, output=cmd.output, note=cmd.note, at=now())
        tasks_uow.commit()


@command_handler(ReconcileOrphans)
def reconcile_orphans(_cmd: ReconcileOrphans, tasks_uow: TasksUnitOfWork, run_launcher: RunLauncher) -> int:
    """Fail the runs a previous process left running: they cannot be followed anymore. Returns how many.

    A run whose terminal outlived the previous Charles (``adopt``) is followed again instead, and stays running.
    One quick transaction, so startup never waits for git. A process still running is not killed: the run's result
    names its pid, its worktree stays, and the proposal it continued is not handed back (an answer would resume the
    same CLI session next to it); the result tells the user to mark it resolved once the process is done. Otherwise
    the proposal gets the run back, and the worktree goes as after a normal end unless a proposal still needs it, in
    the background once committed (``release_later``), its note added to the run's result then.
    """
    leftovers: list[Leftover] = []
    failed = 0
    with tasks_uow:
        for task in tasks_uow.repository.running():
            assert task.id is not None  # ruff: ignore[assert] - loaded from the database
            if run_launcher.adopt(task):
                continue
            failed += 1
            if task.pid is not None and run_launcher.still_running(task.pid, task.cli):
                # Its proposal stays answered: handed back, an answer would resume the session beside the process.
                reason = f"{ORPHANED}; its process (pid {task.pid}) is still running, no longer followed"
                kept = f"{reason}{KEPT_PROPOSAL}" if task.proposal_id is not None else reason
                task.orphan(kept, now(), hand_back=False)
                continue
            if task.worktree_path and not tasks_uow.repository.workdir_in_use(task.worktree_path):
                leftovers.append(Leftover(run_id=task.id, workdir=task.worktree_path, project_dir=task.project_dir))
            task.orphan(ORPHANED, now())
        tasks_uow.commit()
    if leftovers:
        run_launcher.release_later(leftovers)
    return failed


@command_handler(NoteRun)
def note_run(cmd: NoteRun, tasks_uow: TasksUnitOfWork) -> None:
    """Add a note after an ended run's result (what became of its worktree)."""
    with tasks_uow:
        task = tasks_uow.repository.get_by_id(cmd.run_id)
        if task is None or task.status in {"queued", "running"}:
            return
        task.add_note(cmd.note, now())
        tasks_uow.commit()


@command_handler(MarkRunClean)
def mark_run_clean(cmd: MarkRunClean, tasks_uow: TasksUnitOfWork) -> None:
    """Record that a running review found nothing to report on ``cmd.sha``.

    Raises:
        NotFoundError: No such run.
    """
    with tasks_uow:
        task = tasks_uow.repository.get_by_id(cmd.run_id)
        if task is None:
            raise NotFoundError("Run not found")
        task.mark_clean(cmd.sha, now())
        tasks_uow.commit()
