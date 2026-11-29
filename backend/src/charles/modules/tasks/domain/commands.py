"""Tasks commands. Prompts and agent output stay out of ``repr``: the bus logs commands."""

from dataclasses import dataclass
from dataclasses import field

from charles.core.module.domain.commands import Command
from charles.modules.tasks.domain.model import RunContext


@dataclass(frozen=True)
class QueueRun(Command):
    """Queue a headless run in the workspace; returns its id.

    Everything it starts from is resolved by the caller (``charles.app.runs``): the prompt (an agent's goes
    first), model, effort and allowed tools, the prompt version it records, and ``context`` (workspace folders,
    project documentation).
    """

    title: str
    prompt: str = field(repr=False)
    project_dir: str
    cli: str
    context: RunContext
    model: str | None = None
    effort: str | None = None
    allowed_tools: tuple[str, ...] = ()
    agent_id: int | None = None
    source_item_id: int | None = None
    prompt_id: int | None = None
    prompt_version: int | None = None


@dataclass(frozen=True)
class StartQueuedRuns(Command):
    """Start queued runs while fewer than ``limit`` are running; returns how many started."""

    limit: int


@dataclass(frozen=True)
class FinishRun(Command):
    """Record the end of a run's process; ignored when the run is gone or no longer running.

    ``output`` goes to the proposal the run continued; the run's result is ``output`` followed by ``note`` (what
    became of its worktree).
    """

    run_id: int
    exit_code: int
    output: str | None = field(repr=False)
    note: str | None = None


@dataclass(frozen=True)
class NoteRun(Command):
    """Add a note after an ended run's result (what became of its worktree); ignored while it runs or once gone."""

    run_id: int
    note: str


@dataclass(frozen=True)
class MarkRunClean(Command):
    """A running review found nothing to report on commit ``sha`` (``charles review-clean``)."""

    run_id: int
    sha: str


@dataclass(frozen=True)
class ReconcileOrphans(Command):
    """At startup, fail the runs a previous process left running and clean up after them; returns how many."""
