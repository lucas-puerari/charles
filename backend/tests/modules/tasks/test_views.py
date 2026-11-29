"""Run insights on SQLite."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from sqlalchemy import insert

from charles.database.orm.tables.agent import agent_table
from charles.database.orm.tables.prompt import prompt_table
from charles.database.orm.tables.task import task_table
from charles.modules.tasks import views
from tests.conftest import add_session

SINCE = datetime(2026, 11, 1, tzinfo=UTC)
UNTIL = datetime(2026, 11, 8, tzinfo=UTC)


def _run(db, at: datetime, **kw) -> None:
    base = {"title": "Run", "prompt": "p", "project_dir": "/r", "mode": "auto", "status": "done"}
    db.execute(insert(task_table).values(base | {"created_at": at, "updated_at": at} | kw))


def test_run_insights(database):
    first = add_session(database, external_id="a", cost=1.5)
    second = add_session(database, external_id="b", cost=0.25)
    at = SINCE + timedelta(days=2, hours=10)
    with database.session() as db:
        db.execute(insert(prompt_table).values(id=901, name="Review (test)", body="b", created_at=at, updated_at=at))
        db.execute(
            insert(agent_table).values(
                id=901, name="Reviewer (test)", cli="claude", prompt_id=901, created_at=at, updated_at=at
            )
        )
        timed = {"claimed_at": at + timedelta(seconds=2), "finished_at": at + timedelta(seconds=62)}
        _run(db, SINCE - timedelta(days=1))  # before the period
        _run(db, UNTIL)  # after it
        _run(db, at, agent_id=901, prompt_id=901, prompt_version=2, session_id=first, schedule_id=None, **timed)
        # resumed after a proposal: same session, counted once
        _run(
            db,
            at,
            agent_id=901,
            prompt_id=901,
            prompt_version=3,
            session_id=first,
            status="failed",
            result="boom",
            **timed,
        )
        _run(db, at + timedelta(days=1), session_id=second, finished_at=at)  # no agent, never claimed
        _run(db, at + timedelta(days=1), status="running")
    with database.session() as db:
        report = views.run_insights(db, SINCE, UNTIL)
    assert (report.runs, report.done, report.failed, report.active) == (4, 2, 1, 1)
    assert report.cost == 1.75
    assert report.median_seconds == 60.0
    assert report.median_wait_seconds == 2.0
    assert [(d.done, d.failed) for d in report.daily] == [(1, 1), (1, 0)]
    assert [(g.key, g.runs, g.failed, g.cost, g.median_seconds) for g in report.by_agent] == [
        ("No agent", 2, 0, 0.25, None),
        ("Reviewer (test)", 2, 1, 1.5, 60.0),
    ]
    assert [(p.prompt, p.version, p.runs, p.failed) for p in report.by_prompt] == [
        ("Review (test)", 3, 1, 1),
        ("Review (test)", 2, 1, 0),
    ]
    (failure,) = report.recent_failures
    assert (failure.agent, failure.result, failure.finished_at.tzinfo) == ("Reviewer (test)", "boom", UTC)
    assert failure.seconds == 60.0  # claimed to finished, not the wait before


def test_run_insights_of_an_empty_period(database):
    with database.session() as db:
        report = views.run_insights(db, SINCE, UNTIL)
    assert (report.runs, report.cost, report.median_seconds, report.daily, report.by_agent) == (0, 0.0, None, [], [])


def test_finished_runs_latest_per_session(database):
    first = add_session(database, cli="claude", external_id="a", source_path="/t/a.jsonl")
    second = add_session(database, external_id="b")
    at = SINCE + timedelta(days=1)
    with database.session() as db:
        _run(db, SINCE - timedelta(days=1), session_id=first)  # before the period
        _run(db, UNTIL, session_id=second, title="Later")  # after it
        _run(db, at, session_id=first, status="failed", finished_at=at)
        # resumed after a proposal: the latest counts
        _run(db, at, session_id=first, title="Resumed", claimed_at=at - timedelta(seconds=30), finished_at=at)
        _run(db, at, session_id=second, status="failed")
        _run(db, at, session_id=second, status="running")  # not finished
        _run(db, at)  # no session
    with database.session() as db:
        runs = views.finished_runs(db, SINCE, UNTIL)
    assert [(r.title, r.status, r.session_id, r.cli, r.source_path, r.agent) for r in runs] == [
        ("Resumed", "done", first, "claude", "/t/a.jsonl", None),
        ("Run", "failed", second, "pi", None, None),
    ]
    assert runs[0].finished_at.tzinfo == UTC
    assert runs[1].finished_at is None
    assert (runs[0].seconds, runs[1].seconds) == (30.0, None)
