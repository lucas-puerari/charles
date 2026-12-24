"""Tasks repository: runs, and what queueing and starting them reads from other contexts."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.repository import AbstractRepository
from charles.database.orm.tables.proposal import proposal_table
from charles.database.orm.tables.session import agent_session_table
from charles.database.orm.tables.task import task_table
from charles.integrations.agent_cli import launcher
from charles.modules.tasks.domain.model import Task

RUN_ACTIVE = ("queued", "running")
# The statuses of a proposal still waiting for the user or for the run acting on the answer.
PROPOSAL_ACTIVE = ("open", "answered", "waiting")


class TaskRepository(AbstractRepository[Task]):
    """Load and store runs; also the lookups (``RunLookups``) a new run is checked against."""

    id_not_found_message = "Run not found"

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[Task]:
        return list(self.session.scalars(select(Task).order_by(task_table.c.id)))

    def _get_by_id(self, entity_id: int) -> Task | None:
        return self.session.get(Task, entity_id)

    def _add(self, entity: Task) -> None:
        self.session.add(entity)

    def _delete(self, entity: Task) -> None:
        self.session.delete(entity)

    def running(self) -> list[Task]:
        """The runs whose process is running (tracked)."""
        query = select(Task).where(task_table.c.status == "running")
        return [self._track(t) for t in self.session.scalars(query)]

    def queued(self) -> list[Task]:
        """The runs waiting to start, oldest first (tracked)."""
        query = select(Task).where(task_table.c.status == "queued").order_by(task_table.c.created_at)
        return [self._track(t) for t in self.session.scalars(query).all()]

    def session_external_ids(self, session_ids: Iterable[int]) -> set[str]:
        """The CLI session ids of these agent sessions."""
        table = agent_session_table
        return set(self.session.scalars(select(table.c.external_id).where(table.c.id.in_(list(session_ids)))))

    def flush(self) -> None:
        """Send pending changes, so a new run gets its id."""
        self.session.flush()

    def workdir_in_use(self, workdir: str) -> bool:
        """Does an active proposal still need this worktree, to resume the session that lives there?

        Only when the session can be resumed: otherwise the answer starts a new session in a new worktree.
        Reads the ``proposal`` table: active proposals (open, answered, waiting) that follow a run in ``workdir``.
        """
        rows = self.session.scalars(
            select(task_table.c.worktree_path)
            .join(proposal_table, proposal_table.c.task_id == task_table.c.id)
            .where(
                proposal_table.c.status.in_(PROPOSAL_ACTIVE),
                task_table.c.worktree_path == workdir,
                task_table.c.cli.in_(tuple(launcher.RESUME_TEMPLATES)),  # only a resumable session needs its folder
            )
        )
        return rows.first() is not None

    def worktree_busy(self, path: str) -> bool:
        """Is a queued or running run working in ``path``?"""
        query = select(task_table.c.id).where(task_table.c.worktree_path == path, task_table.c.status.in_(RUN_ACTIVE))
        return self.session.scalar(query) is not None
