"""Sessions repository: the ``AgentSession`` aggregate, its usage per day, the ingest cursors and its transcript."""

from datetime import date

from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from charles.core.clock import now
from charles.core.repository import AbstractRepository
from charles.database.orm.tables.session import agent_session_table
from charles.database.orm.tables.session import session_transcript_chunk_table
from charles.database.orm.tables.session import session_transcript_table
from charles.database.orm.tables.session import session_usage_daily_table
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import IngestCursor
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.domain.model import TranscriptChunk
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

    def add_transcript(self, entity: AgentSession, chunks: list[TranscriptChunk], version: int | None = None) -> None:
        """Archive ``chunks`` of the session's transcript; the archive then reaches ``version`` (default: their end).

        The archive's version only moves forward: chunks a backfill adds before the ones already kept leave it.
        A ``version`` with no chunks records an empty source as archived.
        """
        assert entity.id is not None  # ruff: ignore[assert] - loaded or flushed by get_or_create
        session_id = entity.id
        if not chunks and version is None:
            return
        if chunks:
            self.session.execute(
                insert(session_transcript_chunk_table),
                [
                    {
                        "session_id": session_id,
                        "start_offset": c.start,
                        "end_offset": c.end,
                        "raw_bytes": c.raw_bytes,
                        "data": c.data,
                    }
                    for c in chunks
                ],
            )
        table = session_transcript_table
        reach = max(c.end for c in chunks) if version is None else version
        raw, stored = sum(c.raw_bytes for c in chunks), sum(len(c.data) for c in chunks)
        upsert = insert(table).values(
            session_id=session_id, version=reach, raw_bytes=raw, stored_bytes=stored, updated_at=now()
        )
        self.session.execute(
            upsert.on_conflict_do_update(
                index_elements=[table.c.session_id],
                set_={
                    "version": func.max(table.c.version, upsert.excluded.version),
                    "raw_bytes": table.c.raw_bytes + upsert.excluded.raw_bytes,
                    "stored_bytes": table.c.stored_bytes + upsert.excluded.stored_bytes,
                    "updated_at": upsert.excluded.updated_at,
                },
            )
        )

    def replace_chunks(
        self, entity: AgentSession, starts: tuple[int, ...], chunks: tuple[TranscriptChunk, ...]
    ) -> None:
        """Swap the chunks starting at ``starts`` for ``chunks`` (the same bytes); the stored size follows."""
        table, header = session_transcript_chunk_table, session_transcript_table
        self.session.execute(delete(table).where(table.c.session_id == entity.id, table.c.start_offset.in_(starts)))
        self.add_transcript(entity, list(chunks))  # adds their size: the stored size is counted again below
        stored = select(func.coalesce(func.sum(func.length(table.c.data)), 0)).where(table.c.session_id == entity.id)
        raw = select(func.coalesce(func.sum(table.c.raw_bytes), 0)).where(table.c.session_id == entity.id)
        self.session.execute(
            header.update()
            .where(header.c.session_id == entity.id)
            .values(stored_bytes=stored.scalar_subquery(), raw_bytes=raw.scalar_subquery())
        )

    def clear_transcript(self, entity: AgentSession) -> None:
        """Drop the session's archived transcript (its source is read again from the start, or replaced)."""
        chunks, header = session_transcript_chunk_table, session_transcript_table
        self.session.execute(delete(chunks).where(chunks.c.session_id == entity.id))
        self.session.execute(delete(header).where(header.c.session_id == entity.id))

    def cursor(self, source: str, key: str) -> IngestCursor:
        """The cursor of ``(source, key)``, created at the start if missing."""
        found = self.session.get(IngestCursor, (source, key))
        if found is None:
            found = IngestCursor(source=source, key=key)
            self.session.add(found)
        return found
