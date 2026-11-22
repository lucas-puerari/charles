"""Proposals events: what ``tasks`` reacts to (the run acting on an answer, the worktree a resolved one kept)."""

from dataclasses import dataclass
from dataclasses import field

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class ProposalAnswered(Event):
    """The user answered: queue the run that acts on it (``tasks`` answers with ``RunQueued``).

    ``resume_external_id``: the CLI session to resume, in ``worktree_path``. ``workspace_folders`` and
    ``docs_page`` are where the run may go and the documentation it points at, as read when answered.
    """

    proposal_id: int
    title: str
    prompt: str = field(repr=False)
    project_dir: str
    cli: str
    model: str | None
    effort: str | None
    allowed_tools: tuple[str, ...]
    agent_id: int | None
    source_item_id: int | None
    resume_external_id: str | None
    worktree_path: str | None
    workspace_folders: tuple[str, ...]
    docs_page: tuple[str, str, str] | None


@dataclass(frozen=True)
class ProposalResolved(Event):
    """The proposal was closed: the worktree of the run it followed (``task_id``) may go."""

    proposal_id: int
    task_id: int | None
