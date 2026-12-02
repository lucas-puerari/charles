"""Tasks event handlers: the runs other modules ask for, and the worktrees they no longer need.

A run a schedule (``ScheduleFired``) or an answer (``ProposalAnswered``) asks for is queued in its own
transaction; one that cannot be queued is kept, failed with the reason (an answer's goes back into the chat).
A resolved proposal (``ProposalResolved``) frees the worktree it kept for a resume. A run is linked to the agent
session ``sessions`` recorded for it (``CharlesSessionRecorded``).
"""

from pathlib import Path
from typing import Any

from charles.core.clock import now
from charles.core.exceptions import DomainValidationError
from charles.core.registry import event_handler
from charles.integrations.agent_cli.rules import AGENT_CLI_RULES
from charles.integrations.git import worktree as git_worktree
from charles.modules.proposals.domain.events import ProposalAnswered
from charles.modules.proposals.domain.events import ProposalResolved
from charles.modules.schedules.domain.events import ScheduleFired
from charles.modules.sessions.domain.events import CharlesSessionRecorded
from charles.modules.tasks.domain.events import RunQueued
from charles.modules.tasks.domain.model import RunContext
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.domain.model import with_docs
from charles.modules.tasks.service.unit_of_work import TasksUnitOfWork


@event_handler(ScheduleFired)
def queue_scheduled_run(event: ScheduleFired, tasks_uow: TasksUnitOfWork) -> None:
    """Queue the run the schedule asked for; when it cannot be queued, keep it failed with the reason.

    A failed one holds what a queued run would: the allowed tools, and the prompt pointing at the documentation.
    """
    fields: dict[str, Any] = {
        "title": event.title,
        "project_dir": event.project_dir,
        "cli": event.cli,
        "model": event.model,
        "effort": event.effort,
        "agent_id": event.agent_id,
        "schedule_id": event.schedule_id,
        "prompt_id": event.prompt_id,
        "prompt_version": event.prompt_version,
        "max_run_minutes": event.max_run_minutes,
    }
    at = now()
    with tasks_uow:
        try:
            task = Task.queue(
                **fields,
                prompt=event.prompt,
                allowed_tools=event.allowed_tools,
                source_item_id=None,
                at=at,
                context=RunContext(workspace_folders=event.workspace_folders, docs_page=event.docs_page),
                rules=AGENT_CLI_RULES,
            )
        except DomainValidationError as exc:
            task = Task(
                **fields,
                prompt=with_docs(event.prompt, event.docs_page),
                allowed_tools=list(event.allowed_tools),
                mode="auto",
                created_at=at,
                updated_at=at,
            )
            task.fail_to_start(exc.message, at)
        tasks_uow.repository.add(task)
        tasks_uow.commit()


@event_handler(ProposalAnswered)
def queue_answer_run(event: ProposalAnswered, tasks_uow: TasksUnitOfWork) -> None:
    """Queue the run acting on the user's answer, resuming its CLI session in its worktree when it can.

    ``RunQueued`` tells the proposal which run it follows; one that cannot be queued fails right away, and its
    reason goes back into the chat (``RunFinished``).
    """
    fields: dict[str, Any] = {
        "title": event.title,
        "project_dir": event.project_dir,
        "cli": event.cli,
        "model": event.model,
        "effort": event.effort,
        "agent_id": event.agent_id,
        "source_item_id": event.source_item_id,
    }
    at = now()
    with tasks_uow:
        reason = None
        try:
            task = Task.queue(
                **fields,
                prompt=event.prompt,
                allowed_tools=event.allowed_tools,
                schedule_id=None,
                prompt_id=None,
                prompt_version=None,
                at=at,
                context=RunContext(workspace_folders=event.workspace_folders, docs_page=event.docs_page),
                rules=AGENT_CLI_RULES,
            )
        except DomainValidationError as exc:
            reason = exc.message
            task = Task(
                **fields,
                prompt=event.prompt,
                allowed_tools=list(event.allowed_tools),
                mode="auto",
                created_at=at,
                updated_at=at,
            )
        task.proposal_id, task.resume_external_id = event.proposal_id, event.resume_external_id
        if event.worktree_path is not None:
            task.worktree_path = event.worktree_path
        tasks_uow.repository.add(task)
        tasks_uow.repository.flush()
        assert task.id is not None  # ruff: ignore[assert] - flushed
        task.events.append(RunQueued(run_id=task.id, proposal_id=event.proposal_id))
        if reason is not None:
            task.fail_to_start(reason, at)
        tasks_uow.commit()


@event_handler(ProposalResolved)
def release_kept_worktree(event: ProposalResolved, tasks_uow: TasksUnitOfWork) -> None:
    """Remove the worktree the proposal kept for a resume, once no run and no other proposal needs it.

    After the commit nothing is written: git runs outside any transaction (it never raises here).
    """
    if event.task_id is None:
        return
    with tasks_uow:
        repository = tasks_uow.repository
        origin = repository.get_by_id(event.task_id)
        if origin is None or origin.status in {"queued", "running"}:
            return
        path = origin.worktree_path
        if not path or path == origin.project_dir or not Path(path).is_dir():
            return
        if repository.workdir_in_use(path) or repository.worktree_busy(path):
            return
        run_id, project_dir = event.task_id, origin.project_dir
    git_worktree.remove_worktree(run_id, path, project_dir)


@event_handler(CharlesSessionRecorded)
def link_run_session(event: CharlesSessionRecorded, tasks_uow: TasksUnitOfWork) -> None:
    """Link the run to the agent session ``sessions`` recorded for it."""
    with tasks_uow:
        task = tasks_uow.repository.get_by_id(event.run_id)
        if task is None:
            return
        task.link_session(event.session_id)
        tasks_uow.commit()
