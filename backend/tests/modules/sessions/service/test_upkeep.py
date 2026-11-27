"""Upkeep of the transcript archive on the real schema: backfill from the files on disk, compaction, retention."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest
from sqlalchemy import func
from sqlalchemy import select

from charles.app.bootstrap import bootstrap
from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.session import session_transcript_chunk_table
from charles.modules.sessions import views
from charles.modules.sessions.domain.commands import BackfillTranscript
from charles.modules.sessions.domain.commands import ForgetTranscripts
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import TranscriptChunk
from charles.modules.sessions.service import archive
from charles.modules.sessions.service import upkeep
from charles.modules.sessions.service.ingest import claude_code
from charles.modules.sessions.service.ingest import codex
from charles.modules.sessions.service.unit_of_work import SessionsUnitOfWork
from tests.conftest import add_session
from tests.utils.transcripts import archived
from tests.utils.transcripts import assistant
from tests.utils.transcripts import write_lines

NOW = datetime(2027, 6, 1, tzinfo=UTC)
ALL = ("claude", "codex", "opencode", "pi")


def ingest(database, settings, name="s", lines=3):
    path = settings.claude_dir / "projects" / "p" / f"{name}.jsonl"
    write_lines(path, [assistant(f"{name}{i}", "2026-11-10T09:00:00Z") for i in range(lines)])
    claude_code.scan(database, settings.claude_dir, bootstrap(database))
    return path


def session_of(database, cli, external_id) -> AgentSession:
    with database.session() as db:
        return db.scalar(select(AgentSession).filter_by(cli=cli, external_id=external_id))


def forget_archive(database, session_id):
    """As a session read before Charles archived transcripts: a cursor, no chunks."""
    uow = SessionsUnitOfWork(database.session_factory)
    with uow:
        uow.repository.clear_transcript(uow.repository.get_by_id(session_id))
        uow.commit()


def chunk_count(database, session_id) -> int:
    with database.session() as db:
        table = session_transcript_chunk_table
        return db.scalar(select(func.count()).where(table.c.session_id == session_id))


class TestBackfill:
    def test_what_was_read_before_the_archive_is_copied_in_slices(self, database, settings, monkeypatch):
        monkeypatch.setattr(upkeep, "SLICE", 100)
        path = ingest(database, settings)
        session = session_of(database, "claude", "s")
        forget_archive(database, session.id)
        assert archived(database, "claude", "s") is None
        assert upkeep.backfill(database, bootstrap(database), ["claude"]) == path.stat().st_size
        assert archived(database, "claude", "s") == path.read_bytes()
        assert chunk_count(database, session.id) > 1
        assert upkeep.step(database, bootstrap(database), ALL, 0, NOW).backfilled == 0  # nothing left

    def test_a_session_never_read_has_nothing_to_backfill(self, database, settings):
        add_session(database, cli="claude", external_id="new", source_path=str(settings.claude_dir / "new.jsonl"))
        with database.session() as db:
            assert views.unarchived(db, ["claude"]) == []

    def test_the_opening_goes_before_what_the_ingest_archived_since(self, database, settings):
        path = ingest(database, settings, lines=2)
        session = session_of(database, "claude", "s")
        forget_archive(database, session.id)
        with path.open("a", encoding="utf-8") as fh:
            fh.write('{"type": "user"}\n')
        claude_code.scan(database, settings.claude_dir, bootstrap(database))  # archives only the new line
        upkeep.backfill(database, bootstrap(database), ["claude"])
        assert archived(database, "claude", "s") == path.read_bytes()
        with database.session() as db:
            assert views.transcript(db, session.id).version == path.stat().st_size

    def test_a_pass_stops_at_its_budget_and_skips_what_it_cannot_read(self, database, settings, monkeypatch):
        monkeypatch.setattr(upkeep, "BUDGET", 1)
        first, second = ingest(database, settings, "a"), ingest(database, settings, "b")
        gone = ingest(database, settings, "c")
        for name in ("a", "b", "c"):
            forget_archive(database, session_of(database, "claude", name).id)
        gone.unlink()
        second.write_text("short\n")  # rewritten shorter: the ingest reads it again, not the backfill
        bus = bootstrap(database)
        assert upkeep.backfill(database, bus, ["claude"]) == first.stat().st_size
        assert archived(database, "claude", "b") is None
        assert upkeep.backfill(database, bus, ["claude"]) == 0  # "a" done, "b" shorter, "c" gone
        assert upkeep.backfill(database, bus, []) == 0  # a CLI turned off is not read

    def test_a_compressed_codex_rollout(self, database, settings):
        from tests.modules.sessions.service.ingest.test_codex import BASE
        from tests.modules.sessions.service.ingest.test_codex import SID
        from tests.modules.sessions.service.ingest.test_codex import compress
        from tests.modules.sessions.service.ingest.test_codex import rollout

        path = rollout(settings.codex_dir, BASE)
        expected = path.read_bytes()
        codex.scan(database, settings.codex_dir, bootstrap(database))
        packed = compress(path, settings.codex_dir / "archived_sessions" / f"{path.name}.zst")
        codex.scan(database, settings.codex_dir, bootstrap(database))
        session = session_of(database, "codex", SID)
        assert session.source_path == str(packed)
        forget_archive(database, session.id)
        upkeep.backfill(database, bootstrap(database), ["codex"])
        assert archived(database, "codex", SID) == expected


class TestCompact:
    def many_chunks(self, database, settings, n=12):
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        for i in range(n):
            write_lines(path, [assistant(f"m{i}", "2026-11-10T09:00:00Z")], mode="a")
            claude_code.scan(database, settings.claude_dir, bootstrap(database))
        session = session_of(database, "claude", "s")
        with database.session() as db:
            db.get(AgentSession, session.id).last_event_at = NOW - timedelta(hours=1)
            db.commit()
        return path, session.id

    def test_a_quiet_session_has_its_chunks_merged(self, database, settings):
        path, session_id = self.many_chunks(database, settings)
        assert chunk_count(database, session_id) == 12
        assert upkeep.step(database, bootstrap(database), ALL, 180, NOW).compacted == 1
        assert chunk_count(database, session_id) == 1
        assert archived(database, "claude", "s") == path.read_bytes()
        with database.session() as db:
            kept = views.transcript(db, session_id)
        assert (kept.raw_bytes, kept.stored_bytes) == (path.stat().st_size, len(kept.chunks[0]))
        assert upkeep.step(database, bootstrap(database), ALL, 180, NOW).compacted == 0

    def test_runs_stop_at_their_size_and_a_busy_session_waits(self, database, settings, monkeypatch):
        path, session_id = self.many_chunks(database, settings)
        assert upkeep.compact(database, bootstrap(database), NOW - timedelta(hours=2)) == 0  # active since
        monkeypatch.setattr(upkeep, "MERGED", 1)  # no two chunks fit together
        assert upkeep.compact(database, bootstrap(database), NOW) == 0
        monkeypatch.setattr(upkeep, "MERGED", path.stat().st_size // 2)
        assert upkeep.compact(database, bootstrap(database), NOW) == 1
        assert 1 < chunk_count(database, session_id) < 12
        assert archived(database, "claude", "s") == path.read_bytes()


def test_a_session_the_retention_drops_is_not_backfilled(database, settings):
    ingest(database, settings)  # hidden, quiet since 2026-11-10
    forget_archive(database, session_of(database, "claude", "s").id)
    assert upkeep.step(database, bootstrap(database), ALL, 180, NOW).backfilled == 0
    assert upkeep.step(database, bootstrap(database), ALL, 0, NOW).backfilled > 0


class TestRetention:
    def test_only_hidden_sessions_quiet_for_long_lose_their_archive(self, database, settings):
        ingest(database, settings, "hidden")
        ingest(database, settings, "shown")
        ingest(database, settings, "recent")
        with database.session() as db:
            for name, origin, quiet in (
                ("hidden", "terminal", 200),
                ("shown", "charles", 200),
                ("recent", "terminal", 1),
            ):
                row = db.scalar(select(AgentSession).filter_by(external_id=name))
                row.origin, row.last_event_at = origin, NOW - timedelta(days=quiet)
            db.commit()
        assert upkeep.step(database, bootstrap(database), ALL, 0, NOW).forgotten == 0  # 0: kept forever
        assert upkeep.step(database, bootstrap(database), ALL, 180, NOW).forgotten == 1
        assert archived(database, "claude", "hidden") is None
        assert archived(database, "claude", "shown") is not None
        assert archived(database, "claude", "recent") is not None
        assert upkeep.forget(database, bootstrap(database), NOW - timedelta(days=180)) == 0


def test_commands_on_a_session_that_is_gone(database):
    bus = bootstrap(database)
    with pytest.raises(NotFoundError):
        bus.handle(BackfillTranscript(session_id=999, chunk=TranscriptChunk(0, 1, 1, archive.pack(b"x", 0).data)))
    assert bus.handle(ForgetTranscripts(session_ids=(999,))) == 0
