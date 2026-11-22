"""Sessions event handlers: the sessions of the runs Charles starts (``tasks`` events)."""

from charles.core.registry import event_handler
from charles.modules.sessions.domain.events import CharlesSessionRecorded
from charles.modules.sessions.service.unit_of_work import SessionsUnitOfWork
from charles.modules.tasks.domain.events import RunStarted


@event_handler(RunStarted)
def record_charles_session(event: RunStarted, sessions_uow: SessionsUnitOfWork) -> None:
    """Record the CLI session a run was started with as Charles's, in its worktree (created if new)."""
    if event.run_id is None or event.session_external_id is None:
        return
    with sessions_uow:
        session = sessions_uow.repository.get_or_create(event.cli or "", event.session_external_id)
        session.run_by_charles(project_dir=event.workdir or "", title=event.title or "")
        assert session.id is not None  # ruff: ignore[assert] - get_or_create flushes a new session
        session.events.append(CharlesSessionRecorded(run_id=event.run_id, session_id=session.id))
        sessions_uow.commit()
