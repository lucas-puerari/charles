from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import timedelta

import pytest
from sqlalchemy import insert
from sqlalchemy import update

from charles.app.bootstrap import bootstrap
from charles.database.orm.tables.session import agent_session_table
from charles.database.orm.tables.task import task_table
from charles.interfaces.rest.insights.routes.insights import period
from charles.interfaces.rest.insights.routes.insights import period_start
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.domain.model import Usage
from charles.modules.sessions.service.ingest import claude_code
from tests.conftest import add_session
from tests.utils.repos import make_repo
from tests.utils.repos import make_worktree
from tests.utils.transcripts import assistant
from tests.utils.transcripts import prompt
from tests.utils.transcripts import write_lines


class TestInsights:
    def test_empty(self, client):
        data = client.get("/api/insights?days=7").json()
        assert data["totals"]["requests"] == 0
        assert data["top_sessions"] == []

    def test_aggregates(self, client, settings, database):
        today = datetime.now(UTC).replace(microsecond=0).isoformat()
        write_lines(
            settings.claude_dir / "projects" / "p" / "a.jsonl", [prompt(today), assistant("m1", today, cache_read=300)]
        )
        write_lines(settings.claude_dir / "projects" / "p" / "b.jsonl", [assistant("m2", today, cache_read=100)])
        write_lines(settings.claude_dir / "projects" / "p" / "c.jsonl", [assistant("m3", today, cache_read=999)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:  # c was started outside Charles: its usage is left out
            db.execute(
                update(agent_session_table).where(agent_session_table.c.external_id != "c").values(origin="charles-run")
            )
            db.execute(update(agent_session_table).values(online=True))
        data = client.get("/api/insights?days=30").json()
        assert data["online"] == 2
        assert data["totals"]["sessions"] == 2
        assert data["totals"]["cache_read"] == 400
        assert data["by_cli"][0]["key"] == "claude"
        assert data["by_project"] == []  # /work/proj is no checkout on disk: no main project to count for
        assert data["by_model"][0]["sessions"] == 2
        assert data["previous"]["requests"] == 0
        assert data["runs"]["runs"] == 0
        assert data["inbox"]["by_kind"] == []
        assert data["decisions"]["open"] == 0
        assert data["top_sessions"][0]["share"] == 0.75
        assert len(data["daily"]) == 1


def test_cost_by_project_counts_main_checkouts_only(client, database, tmp_path):
    app = make_repo(tmp_path / "app")
    feat = make_worktree(app, tmp_path / "app-feat")
    notes = tmp_path / "notes"
    notes.mkdir()
    booked = {
        str(app): 1.0,
        f"{app}/.charles/worktrees/run-3": 2.0,  # a run's worktree: its repo's
        str(feat): 4.0,  # a worktree: its main checkout's
        str(notes): 8.0,  # no checkout: left out
        str(tmp_path / "gone"): 16.0,  # gone: left out
    }
    today = date.today()  # ruff: ignore[call-date-today] - usage per local day
    with database.session() as session:
        for i, (path, cost) in enumerate(booked.items()):
            sid = add_session(database, external_id=f"s{i}", project_dir=path)
            session.add(SessionUsageDaily(session_id=sid, day=today, usage=Usage(requests=1, cost=cost)))
    data = client.get("/api/insights?days=7").json()
    assert [(r["key"], r["sessions"], r["cost"]) for r in data["by_project"]] == [(str(app.resolve()), 3, 7.0)]
    assert data["totals"]["cost"] == 31.0  # the totals still count every session


def test_period_starts_at_local_midnight():
    start = period_start(date(2026, 11, 21))
    assert start.tzinfo == UTC
    assert start.astimezone().replace(tzinfo=None) == datetime(2026, 11, 21)


def test_a_period_is_the_last_days_or_the_days_it_names():
    today = date(2026, 11, 27)
    assert period(7, None, None, today) == (date(2026, 11, 21), today)
    assert period(7, date(2026, 10, 1), date(2026, 10, 3), today) == (date(2026, 10, 1), date(2026, 10, 3))


def test_a_period_from_to_reports_its_days_and_leaves_out_the_rest(client, database):
    sid = add_session(database, external_id="s")
    with database.session() as session:
        for day, cost in ((date(2026, 10, 1), 1.0), (date(2026, 10, 3), 2.0), (date(2026, 10, 4), 4.0)):
            session.add(SessionUsageDaily(session_id=sid, day=day, usage=Usage(requests=1, cost=cost)))
    data = client.get("/api/insights?from=2026-10-01&to=2026-10-03").json()
    assert (data["start"], data["end"], data["days"]) == ("2026-10-01", "2026-10-03", 3)
    assert data["totals"]["cost"] == 3.0
    assert client.get("/api/insights/trajectories?from=2026-10-01&to=2026-10-03").json()["runs"] == 0


@pytest.mark.parametrize(
    ("query", "detail"),
    [
        ("from=2026-10-01", "both its first day"),
        ("to=2026-10-01", "both its first day"),
        ("from=2026-10-03&to=2026-10-01", "cannot end before"),
        ("from=2025-01-01&to=2026-01-02", "at most 366 days"),
    ],
)
def test_a_period_must_be_a_whole_range_of_at_most_a_year(client, query, detail):
    for path in ("/api/insights", "/api/insights/trajectories"):
        response = client.get(f"{path}?{query}")
        assert response.status_code == 400
        assert detail in response.json()["detail"]


class TestTrajectories:
    def run(self, database, session_id: int, **kw) -> None:
        now = datetime.now(UTC)
        base = {"title": "Run", "prompt": "p", "project_dir": "/r", "mode": "auto", "status": "done"}
        with database.session() as db:
            values = base | {"created_at": now, "updated_at": now, "session_id": session_id} | kw
            db.execute(insert(task_table).values(values))

    def test_steps_of_readable_runs(self, client, database, tmp_path):
        ts = datetime.now(UTC).isoformat()
        call = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "glab api x"}}
        failed = {"type": "tool_result", "tool_use_id": "t1", "content": "Exit code 1\nfatal: gone", "is_error": True}
        path = tmp_path / "a.jsonl"
        write_lines(
            path,
            [
                prompt(ts, "review it"),
                {"type": "assistant", "timestamp": ts, "message": {"id": "m1", "content": [call]}},
                {"type": "user", "timestamp": ts, "message": {"role": "user", "content": [failed]}},
            ],
        )
        claimed = datetime.now(UTC)
        self.run(
            database,
            add_session(database, cli="claude", external_id="a", source_path=str(path)),
            claimed_at=claimed,
            finished_at=claimed + timedelta(minutes=3),
        )
        self.run(database, add_session(database, cli="claude", external_id="b", source_path=str(tmp_path / "gone")))
        self.run(database, add_session(database, cli="pi", external_id="c", source_path=str(path)))
        client.put("/api/runs/clis/pi", json={"enabled": False})  # turned off: never read
        data = client.get("/api/insights/trajectories?days=7").json()
        assert (data["runs"], data["unreadable"]) == (1, 2)
        assert data["by_agent"][0]["agent"] == "No agent"
        assert data["signatures"][0]["signature"] == "glab api: fatal: gone"
        (recent,) = data["recent"]
        assert [(s["category"], s["failed"]) for s in recent["steps"]] == [("prompt", False), ("provider", True)]
        assert recent["seconds"] == 180.0
