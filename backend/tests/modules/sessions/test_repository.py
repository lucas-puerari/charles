"""Sessions repository and views on the real schema."""

from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import timedelta

from sqlalchemy import select

from charles.modules.sessions import views
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.domain.model import TranscriptChunk
from charles.modules.sessions.domain.model import Usage
from charles.modules.sessions.service.unit_of_work import SessionsUnitOfWork
from tests.conftest import add_session

DAY = date.today()  # ruff: ignore[call-date-today] - insights count local days back from today
WEEK = (DAY - timedelta(days=6), DAY)


def test_get_or_create_usage_and_cursor(database):
    uow = SessionsUnitOfWork(database.session_factory)
    with uow:
        repo = uow.repository
        created = repo.get_or_create("claude", "s1")
        assert created.id is not None
        assert repo.get_or_create("claude", "s1") is created
        repo.book_usage(created, DAY, Usage(requests=1, cost=0.5))
        repo.session.flush()
        repo.book_usage(created, DAY, Usage(requests=2))
        repo.cursor("claude", "/a.jsonl").advance(offset=3, size=3, mtime=1.0, state={"k": 1})
        assert repo.cursor("claude", "/a.jsonl").offset == 3
        uow.commit()
    with database.session() as session:
        (daily,) = session.scalars(select(SessionUsageDaily)).all()
        assert (daily.requests, daily.cost) == (3, 0.5)
        cursor = views.get_cursor(session, "claude", "/a.jsonl")
        assert (cursor.offset, cursor.state) == (3, {"k": 1})
        assert views.get_cursor(session, "claude", "/missing").offset == 0
    with uow:
        session_row = uow.repository.get_by_id(created.id)
        assert session_row is not None
        assert session_row.events == []  # reset on load
        uow.repository.clear_usage(session_row)
        uow.commit()
    with database.session() as session:
        assert session.scalars(select(SessionUsageDaily)).all() == []


def test_get_all_online_and_delete(database):
    add_session(database, cli="pi", external_id="a", online=True, pid=1)
    add_session(database, cli="pi", external_id="b")
    add_session(database, cli="claude", external_id="c", online=True)
    uow = SessionsUnitOfWork(database.session_factory)
    with uow:
        assert [s.external_id for s in uow.repository.get_all()] == ["a", "b", "c"]
        assert [s.external_id for s in uow.repository.online("pi")] == ["a"]
        uow.repository.delete(uow.repository.get_all()[1])
        uow.repository.add(AgentSession(cli="pi", external_id="d"))
        uow.commit()
    with uow:
        assert [s.external_id for s in uow.repository.get_all()] == ["a", "c", "d"]


def test_lookups_and_inbox(database):
    now = datetime.now(UTC)
    add_session(database, external_id="waiting", online=True, status="waiting", last_event_at=now)
    add_session(database, external_id="error", online=True, status="error", last_event_at=now)
    add_session(database, external_id="offline", status="waiting")
    with database.session() as session:
        assert views.find_session(session, 999) is None
        assert views.get_session(session, 999) is None
        (listing,) = views.inbox_sessions(session)
        assert (listing.session.external_id, listing.trigger, listing.source, listing.schedule_id) == (
            "waiting",
            "manual",
            "external",
            None,
        )


def test_insights_name_the_unknown_project(database):
    sid = add_session(database, cli="claude", external_id="x", online=True)
    with database.session() as session:
        session.add(SessionUsageDaily(session_id=sid, day=DAY, usage=Usage(requests=1, cache_read=0)))
    with database.session() as session:
        report = views.insights(session, *WEEK)
    assert report.online == 1
    assert [r.key for r in report.by_project] == ["(unknown)"]
    assert report.top_sessions[0].share == 0.0
    assert report.top_sessions[0].seconds is None  # never active: no span


def test_insights_time_each_top_session_first_to_last_activity(database):
    start = datetime(2026, 11, 17, 10, tzinfo=UTC)
    sid = add_session(database, external_id="t", started_at=start, last_event_at=start + timedelta(minutes=85))
    with database.session() as session:
        session.add(SessionUsageDaily(session_id=sid, day=DAY, usage=Usage(requests=1, cache_read=5)))
    with database.session() as session:
        report = views.insights(session, *WEEK)
    assert report.top_sessions[0].seconds == 85 * 60


def test_insights_group_run_worktrees_under_their_repo(database):
    run = add_session(database, external_id="r", project_dir="/repo/.charles/worktrees/run-7", model="m", cost=2.0)
    own = add_session(database, external_id="o", project_dir="/repo", cost=1.0)
    with database.session() as session:
        for sid, cost in ((run, 2.0), (own, 1.0)):
            session.add(SessionUsageDaily(session_id=sid, day=DAY, usage=Usage(requests=1, cost=cost)))
        session.add(SessionUsageDaily(session_id=own, day=DAY - timedelta(days=7), usage=Usage(requests=4)))
    with database.session() as session:
        report = views.insights(session, *WEEK)
    assert [(r.key, r.sessions, r.cost) for r in report.by_project] == [("/repo", 2, 3.0)]
    assert [r.key for r in report.by_model] == ["m", "(unknown)"]
    assert report.previous.requests == 4


def test_insights_cover_their_period_only(database):
    sid = add_session(database, external_id="p", project_dir="/repo", model="m", cli="claude")
    start, end = date(2026, 11, 10), date(2026, 11, 12)
    with database.session() as session:
        for day, requests in ((start, 1), (end, 2), (end + timedelta(days=1), 16), (start - timedelta(days=3), 4)):
            session.add(SessionUsageDaily(session_id=sid, day=day, usage=Usage(requests=requests, cache_read=1)))
        session.add(SessionUsageDaily(session_id=sid, day=start - timedelta(days=4), usage=Usage(requests=32)))
    with database.session() as session:
        report = views.insights(session, start, end)
    assert (report.start, report.end, report.days) == (start, end, 3)
    assert report.totals.requests == 3  # the day after the period is left out
    assert [d.day for d in report.daily] == [start, end]
    assert [(r.key, r.requests) for r in report.by_project + report.by_cli + report.by_model] == [
        ("/repo", 3),
        ("claude", 3),
        ("m", 3),
    ]
    assert report.top_sessions[0].cache_read == 2
    assert report.previous.requests == 4  # the 3 days before: the 4th day before is out


def test_a_transcript_is_archived_chunk_by_chunk_and_cleared(database):
    uow = SessionsUnitOfWork(database.session_factory)
    with uow:
        repo = uow.repository
        session = repo.get_or_create("claude", "s1")
        repo.add_transcript(session, [])  # nothing read: nothing kept
        repo.add_transcript(session, [TranscriptChunk(10, 30, 20, b"later")])
        repo.add_transcript(session, [TranscriptChunk(0, 10, 10, b"first")])  # a backfill: the reach stays
        uow.commit()
    with database.session() as db:
        kept = views.transcript(db, session.id)
        assert kept == views.ArchivedTranscript(version=30, raw_bytes=30, stored_bytes=10, chunks=[b"first", b"later"])
        assert views.transcript(db, 999) is None
    with uow:
        uow.repository.add_transcript(uow.repository.get_by_id(session.id), [], version=5)
        uow.repository.add_transcript(uow.repository.get_by_id(session.id), [TranscriptChunk(30, 31, 1, b"x")], 99)
        uow.commit()
    with database.session() as db:
        assert views.transcript(db, session.id).version == 99
    with uow:
        uow.repository.clear_transcript(uow.repository.get_by_id(session.id))
        uow.commit()
    with database.session() as db:
        assert views.transcript(db, session.id) is None
