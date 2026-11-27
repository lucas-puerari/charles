"""Sessions command handlers, with an in-memory repository."""

from datetime import UTC
from datetime import date
from datetime import datetime

from charles.modules.sessions.domain.commands import ApplySessionDelta
from charles.modules.sessions.domain.commands import ApplySessionTotals
from charles.modules.sessions.domain.commands import MarkLive
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import IngestCursor
from charles.modules.sessions.domain.model import LiveSession
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.domain.model import SessionTotals
from charles.modules.sessions.domain.model import TranscriptChunk
from charles.modules.sessions.domain.model import Usage
from charles.modules.sessions.service.handlers.command_handlers import apply_session_delta
from charles.modules.sessions.service.handlers.command_handlers import apply_session_totals
from charles.modules.sessions.service.handlers.command_handlers import mark_live
from tests.utils.fakes import FakeUnitOfWork

T0 = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)
DAY = date(2026, 11, 10)


class InMemorySessions:
    def __init__(self, *sessions: AgentSession) -> None:
        self.seen: dict[int, AgentSession] = {}
        self.sessions = {(s.cli, s.external_id): s for s in sessions}
        self.usage: dict[tuple[str, date], Usage] = {}
        self.cursors: dict[tuple[str, str], IngestCursor] = {}
        self.transcripts: dict[str, list[TranscriptChunk]] = {}

    def get_or_create(self, cli: str, external_id: str) -> AgentSession:
        session = self.sessions.setdefault((cli, external_id), AgentSession(cli=cli, external_id=external_id))
        self.seen[id(session)] = session
        return session

    def online(self, cli: str) -> list[AgentSession]:
        return [s for (c, _), s in self.sessions.items() if c == cli and s.online]

    def book_usage(self, session: AgentSession, day: date, usage: Usage) -> None:
        current = self.usage.setdefault((session.external_id, day), Usage())
        current.requests += usage.requests
        current.tokens_in += usage.tokens_in

    def clear_usage(self, session: AgentSession) -> None:
        self.usage = {k: v for k, v in self.usage.items() if k[0] != session.external_id}

    def add_transcript(self, session: AgentSession, chunks: list[TranscriptChunk], version: int | None = None) -> None:
        self.transcripts.setdefault(session.external_id, []).extend(chunks)

    def clear_transcript(self, session: AgentSession) -> None:
        self.transcripts.pop(session.external_id, None)

    def cursor(self, source: str, key: str) -> IngestCursor:
        return self.cursors.setdefault((source, key), IngestCursor(source=source, key=key))


def _delta(requests: int, status: str = "idle") -> SessionDelta:
    delta = SessionDelta(source_path="/s1.jsonl", status=status, status_at=T0)
    delta.usage_for(DAY).requests = requests
    return delta


def _chunk(delta: SessionDelta, **kw) -> ApplySessionDelta:
    base = {"cli": "claude", "external_id": "s1", "source": "claude", "key": "/s1.jsonl", "delta": delta}
    return ApplySessionDelta(**(base | {"offset": 10, "size": 12, "mtime": 1.0} | kw))


def test_apply_session_delta_books_usage_and_moves_the_cursor():
    uow = FakeUnitOfWork(InMemorySessions())
    apply_session_delta(_chunk(_delta(2), state={"recent_ids": ["m1"]}), uow)
    repo = uow.repository
    session = repo.sessions["claude", "s1"]
    assert (session.requests, session.status, session.source_path) == (2, "idle", "/s1.jsonl")
    assert repo.usage == {("s1", DAY): Usage(requests=2)}
    cursor = repo.cursors["claude", "/s1.jsonl"]
    assert (cursor.offset, cursor.size, cursor.mtime, cursor.state) == (10, 12, 1.0, {"recent_ids": ["m1"]})
    assert uow.committed == 1

    apply_session_delta(_chunk(_delta(1), offset=4, size=4, mtime=2.0, restart=True), uow)
    assert session.requests == 1  # reset, then the re-read chunk
    assert repo.usage == {("s1", DAY): Usage(requests=1)}
    assert (cursor.offset, cursor.state) == (4, {"recent_ids": ["m1"]})  # no new state: kept


def test_apply_session_delta_archives_its_chunk_and_drops_the_old_ones_on_a_restart():
    uow = FakeUnitOfWork(InMemorySessions())
    first, second = TranscriptChunk(0, 10, 10, b"a"), TranscriptChunk(10, 12, 2, b"b")
    apply_session_delta(_chunk(_delta(1), chunk=first), uow)
    apply_session_delta(_chunk(_delta(1), chunk=second), uow)
    apply_session_delta(_chunk(_delta(0)), uow)  # nothing new read
    assert uow.repository.transcripts == {"s1": [first, second]}
    again = TranscriptChunk(0, 4, 4, b"c")
    apply_session_delta(_chunk(_delta(1), restart=True, chunk=again), uow)
    assert uow.repository.transcripts == {"s1": [again]}


def test_a_chunk_stays_out_of_the_command_repr():
    command = _chunk(_delta(1), chunk=TranscriptChunk(0, 6, 6, b"secret"))
    assert "secret" not in repr(command)
    assert "secret" not in repr(command.chunk)


def test_apply_session_delta_leaves_a_live_status_alone():
    live = AgentSession(cli="claude", external_id="s1", pid=5, status="waiting")
    uow = FakeUnitOfWork(InMemorySessions(live))
    apply_session_delta(_chunk(_delta(1), live_owns_status=True), uow)
    assert (live.status, live.requests) == ("waiting", 1)


def test_apply_session_totals_books_the_increase():
    running = AgentSession(cli="opencode", external_id="b", pid=9, status="running", tokens_in=5)
    uow = FakeUnitOfWork(InMemorySessions(running))
    totals = (
        SessionTotals("a", "/w", "A", None, started_at=T0, updated_at=T0, tokens_in=10),
        SessionTotals("b", "/w", "B", None, started_at=T0, updated_at=T0, tokens_in=8),
    )
    cmd = ApplySessionTotals(cli="opencode", source="opencode", key="/oc.db", sessions=totals, last_updated_ms=99)
    assert apply_session_totals(cmd, uow) == 2
    repo = uow.repository
    assert repo.sessions["opencode", "a"].status == "idle"
    assert (running.status, running.tokens_in) == ("running", 8)
    assert repo.usage["b", T0.astimezone().date()].tokens_in == 3
    assert repo.cursors["opencode", "/oc.db"].state == {"last_updated_ms": 99}
    assert uow.committed == 1


def test_mark_live_counts_changes():
    stale = AgentSession(cli="pi", external_id="old", online=True, pid=3)
    other_cli = AgentSession(cli="claude", external_id="c", online=True, pid=4)
    uow = FakeUnitOfWork(InMemorySessions(stale, other_cli))
    cmd = MarkLive(cli="pi", live=(LiveSession("new", 42, status="running"),))
    assert mark_live(cmd, uow) == 2
    assert (stale.online, stale.pid, other_cli.online) == (False, None, True)
    assert mark_live(cmd, uow) == 0
    assert uow.committed == 2


def test_commands_keep_their_payload_out_of_logs():
    from charles.modules.sessions.domain.commands import ApplySessionTotals
    from charles.modules.sessions.domain.commands import MarkLive

    assert "sessions=" not in repr(
        ApplySessionTotals(cli="opencode", source="s", key="k", sessions=(), last_updated_ms=1)
    )
    assert repr(MarkLive(cli="pi", live=())) == "MarkLive(cli='pi')"
