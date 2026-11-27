"""The session aggregate, its usage and the ingest cursor: rules only, no database."""

from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import timedelta

import pytest

from charles.core.exceptions import InvalidOperationError
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import IngestCursor
from charles.modules.sessions.domain.model import LiveSession
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.domain.model import SessionTotals
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.domain.model import Usage

T0 = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)
DAY = date(2026, 11, 10)


def session(**kw) -> AgentSession:
    return AgentSession(**({"cli": "claude", "external_id": "s1"} | kw))


def test_a_new_session_is_idle_offline_and_empty():
    s = session()
    assert (s.id, s.status, s.online, s.origin, s.headless, s.cost, s.turns) == (
        None,
        "idle",
        False,
        "terminal",
        False,
        0.0,
        0,
    )
    assert s.events == []


def test_resume_command():
    row = AgentSession(cli="claude", external_id="abc", project_dir="/my dir")
    assert row.resume_command == "cd '/my dir' && claude --resume abc"
    assert AgentSession(cli="opencode", external_id="x", project_dir=None).resume_command == "opencode --session x"
    assert AgentSession(cli="other", external_id="x").resume_command is None


def test_activity_states():
    now = datetime.now(UTC)
    assert session(online=True, status="idle").activity == "online"
    for cli in ("claude", "pi", "opencode"):  # a running process decides, never a recent timestamp
        assert (
            AgentSession(cli=cli, external_id="x", online=False, status="running", last_event_at=now).activity
            == "offline"
        )


def test_classify():
    assert session().classify(linked=False, scheduled=False) == ("manual", "external")
    assert session(headless=True).classify(linked=False, scheduled=False) == ("automatic", "external")
    assert session(headless=True, origin="charles").classify(linked=False, scheduled=False) == ("manual", "internal")
    assert session().classify(linked=True, scheduled=False) == ("manual", "internal")
    assert session().classify(linked=True, scheduled=True) == ("automatic", "internal")


def test_usage_and_delta_helpers():
    assert Usage().is_zero()
    assert not Usage(cost=0.1).is_zero()
    delta = SessionDelta()
    delta.see(T0 + timedelta(minutes=1))
    delta.see(T0)
    delta.see(T0 + timedelta(minutes=2))
    assert (delta.started_at, delta.last_event_at) == (T0, T0 + timedelta(minutes=2))
    delta.set_status("running", T0 + timedelta(minutes=1))
    delta.set_status("idle", T0)  # older: ignored
    assert delta.status == "running"
    delta.usage_for(DAY).turns += 1
    assert delta.usage_for(DAY).turns == 1


def test_apply_merges_metadata_and_books_usage():
    s = session(project_dir="/kept", started_at=(T0 - timedelta(hours=1)).replace(tzinfo=None))
    delta = SessionDelta(
        project_dir="/ignored",
        title="t" * 400,
        model="m",
        source_path="/p.jsonl",
        headless=True,
        started_at=T0,
        last_event_at=T0,
        status="running",
        status_at=T0,
    )
    delta.usage_for(DAY).requests = 2
    delta.usage_for(DAY).cost = 0.5
    delta.usage_for(DAY + timedelta(days=1))  # zero: not booked
    booked = s.apply(delta)
    assert booked == {DAY: Usage(requests=2, cost=0.5)}
    assert (s.project_dir, len(s.title or ""), s.model, s.source_path, s.headless) == (
        "/kept",
        300,
        "m",
        "/p.jsonl",
        True,
    )
    assert s.started_at == (T0 - timedelta(hours=1)).replace(tzinfo=None)  # earlier start kept
    assert (s.last_event_at, s.status, s.status_at, s.requests, s.cost) == (T0, "running", T0, 2, 0.5)

    s.apply(
        SessionDelta(headless=False, last_event_at=T0 - timedelta(hours=1), status="idle", status_at=T0 - timedelta(1))
    )
    assert (s.headless, s.last_event_at, s.status) == (True, T0, "running")  # sticky, newer kept

    fresh = session()
    fresh.apply(SessionDelta(project_dir="/new", started_at=T0))
    assert (fresh.project_dir, fresh.started_at, fresh.title) == ("/new", T0, None)


def test_live_process_owns_the_status():
    s = session(pid=7, status="waiting")
    s.apply(SessionDelta(status="idle", status_at=T0), live_owns_status=True)
    assert s.status == "waiting"
    s.apply(SessionDelta(status="idle", status_at=T0))
    assert s.status == "idle"
    offline = session(status="waiting")
    offline.apply(SessionDelta(status="idle", status_at=T0), live_owns_status=True)
    assert offline.status == "idle"


def test_delta_to_totals_and_reset():
    s = session(tokens_in=10, cost=1.0, requests=3, turns=2)
    totals = SessionTotals("s1", "/w", "T", "m", started_at=T0, updated_at=T0, tokens_in=25, cost=1.5, cache_read=4)
    delta = s.delta_to(totals)
    assert (delta.project_dir, delta.title, delta.model, delta.started_at, delta.last_event_at) == (
        "/w",
        "T",
        "m",
        T0,
        T0,
    )
    assert (delta.status, delta.status_at) == ("idle", T0)
    assert delta.daily == {T0.astimezone().date(): Usage(tokens_in=15, cache_read=4, cost=0.5)}
    s.reset_usage()
    assert (s.requests, s.turns, s.tokens_in, s.cost) == (0, 0, 0, 0.0)
    assert isinstance(s.cost, float)


def test_mark_online_and_offline():
    s = session(title="kept", last_event_at=T0.replace(tzinfo=None))
    later = T0 + timedelta(minutes=5)
    live = LiveSession("s1", 42, status="running", status_at=later, project_dir="/w", title="x" * 400, started_at=T0)
    assert s.mark_online(live)
    assert (s.online, s.pid, s.status, s.status_at, s.last_event_at) == (True, 42, "running", later, later)
    assert (s.project_dir, s.title, s.started_at) == ("/w", "kept", T0)
    assert not s.mark_online(LiveSession("s1", 42, status_at=T0))  # an older update leaves the last event
    assert s.last_event_at == later
    untitled = session()
    untitled.mark_online(LiveSession("s1", 1, title="y" * 400))
    assert (untitled.title, untitled.status, untitled.last_event_at) == ("y" * 300, "idle", None)
    s.mark_offline()
    assert (s.online, s.pid) == (False, None)


def test_run_by_charles():
    s = session()
    s.run_by_charles(project_dir="/wt", title="z" * 400)
    assert (s.origin, s.project_dir, s.status, s.title) == ("charles", "/wt", "running", "z" * 300)


def test_daily_usage_and_cursor():
    daily = SessionUsageDaily(session_id=1, day=DAY)
    daily.add(Usage(requests=1, cost=0.25))
    daily.add(Usage(requests=2, tokens_in=5))
    assert (daily.requests, daily.tokens_in, daily.cost, daily.turns) == (3, 5, 0.25, 0)
    assert SessionUsageDaily(session_id=1, day=DAY, usage=Usage(turns=4)).turns == 4

    cursor = IngestCursor(source="claude", key="/a.jsonl")
    assert (cursor.offset, cursor.state) == (0, {})
    assert not cursor.is_current(10, 1.0)
    cursor.advance(offset=8, size=10, mtime=1.0, state={"recent_ids": ["m1"]})
    assert cursor.is_current(10, 1.0)
    cursor.advance(offset=10, size=10, mtime=2.0)
    assert (cursor.offset, cursor.mtime, cursor.state) == (10, 2.0, {"recent_ids": ["m1"]})


def test_a_session_in_charles_terminal_is_controllable():
    s = session()
    assert not s.controllable
    assert s.mark_online(LiveSession("s1", 42, terminal="charles-claude-1"))
    assert s.controllable
    assert s.mark_online(LiveSession("s1", 42))  # the same process, no longer in a terminal of Charles
    assert not s.controllable
    s.mark_online(LiveSession("s1", 42, terminal="charles-claude-1"))
    s.mark_offline()
    assert (s.terminal, s.controllable) == (None, False)


def test_a_session_seen_in_charles_terminal_came_from_charles_run_for_good():
    s = session()
    s.mark_online(LiveSession("s1", 42))  # outside Charles' terminal: still from elsewhere
    assert s.origin == "terminal"
    s.mark_online(LiveSession("s1", 42, terminal="charles-claude-1"))
    s.mark_offline()
    assert s.origin == "charles-run"
    s.run_by_charles(project_dir="/wt", title="t")
    assert s.origin == "charles"
    s.mark_online(LiveSession("s1", 42, terminal="charles-claude-1"))  # a run is never downgraded
    assert s.origin == "charles"


def test_check_input_says_why_charles_cannot_type():
    s = session()
    with pytest.raises(InvalidOperationError, match="not running"):
        s.check_input()
    s.mark_online(LiveSession("s1", 42, status="waiting"))
    with pytest.raises(InvalidOperationError, match="not running"):
        s.check_input()
    s.mark_online(LiveSession("s1", 42, status="running", terminal="t"))
    with pytest.raises(InvalidOperationError, match="working"):
        s.check_input()
    for status in ("waiting", "idle"):
        s.mark_online(LiveSession("s1", 42, status=status, terminal="t"))
        assert s.check_input() == "t"


def test_a_session_seen_in_a_run_terminal_is_recorded_as_that_run_s():
    s = session()
    s.id = 7
    s.mark_online(LiveSession("s1", 42, terminal="charles-run-3", run_id=3))
    assert s.origin == "charles"
    assert [(e.run_id, e.session_id) for e in s.events] == [(3, 7)]
    s.mark_online(LiveSession("s1", 42, terminal="charles-run-3", run_id=3))
    assert len(s.events) == 1  # recorded once
