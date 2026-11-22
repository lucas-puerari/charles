"""Sessions unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.repository import SessionRepository


class SessionsUnitOfWork(GenericSqlAlchemyUnitOfWork[AgentSession, SessionRepository]):
    """A transaction over sessions, their usage per day and the ingest cursors."""

    repository_class = SessionRepository
