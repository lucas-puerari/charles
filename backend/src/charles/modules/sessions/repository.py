"""Sessions repository: the ``AgentSession`` aggregate, its usage per day and the ingest cursors."""

from datetime import date

from sqlalchemy import delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.repository import AbstractRepository
from charles.database.orm.tables.session import agent_session_table
from charles.database.orm.tables.session import session_usage_daily_table
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import IngestCursor
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.domain.model import Usage


class SessionRepository(AbstractRepository[AgentSession]):
    """Sessions by id or by their CLI identity, plus the rows the module keeps beside them."""

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[AgentSession]:
        return list(self.session.scalars(select(AgentSession).order_by(agent_session_table.c.id)))

    def _get_by_id(self, entity_id: int) -> AgentSession | None:
        return self.session.get(AgentSession, entity_id)

    def _add(self, entity: AgentSession) -> None:
        self.session.add(entity)

    def _delete(self, entity: AgentSession) -> None:
        self.session.delete(entity)

    def get_or_create(self, cli: str, external_id: str) -> AgentSession:
        """The session with this CLI identity (tracked), created empty and flushed (so it has an id) if missing."""
        found = self.session.scalar(
            select(AgentSession).where(
                agent_session_table.c.cli == cli, agent_session_table.c.external_id == external_id
            )
        )
        if found is not None:
            return self._track(found)
        created = AgentSession(cli=cli, external_id=external_id)
        self.add(created)
        self.session.flush()
        return created

    def online(self, cli: str) -> list[AgentSession]:
        """The sessions of ``cli`` currently marked online (tracked)."""
        query = select(AgentSession).where(agent_session_table.c.cli == cli, agent_session_table.c.online.is_(True))
        return [self._track(s) for s in self.session.scalars(query)]

    def book_usage(self, entity: AgentSession, day: date, usage: Usage) -> None:
        """Add ``usage`` to the session's row for ``day``, creating it the first time."""
        assert entity.id is not None  # ruff: ignore[assert] - loaded or flushed by get_or_create
        daily = self.session.get(SessionUsageDaily, (entity.id, day))
        if daily is None:
            self.session.add(SessionUsageDaily(session_id=entity.id, day=day, usage=usage))
        else:
            daily.add(usage)

    def clear_usage(self, entity: AgentSession) -> None:
        """Delete the session's usage per day (the aggregate resets its own counters)."""
        table = session_usage_daily_table
        self.session.execute(delete(table).where(table.c.session_id == entity.id))

    def cursor(self, source: str, key: str) -> IngestCursor:
        """The cursor of ``(source, key)``, created at the start if missing."""
        found = self.session.get(IngestCursor, (source, key))
        if found is None:
            found = IngestCursor(source=source, key=key)
            self.session.add(found)
        return found
