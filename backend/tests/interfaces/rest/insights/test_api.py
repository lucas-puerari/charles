from datetime import UTC
from datetime import date
from datetime import datetime

from sqlalchemy import update

from charles.app.bootstrap import bootstrap
from charles.database.orm.tables.session import agent_session_table
from charles.interfaces.rest.insights.routes.insights import period_start
from charles.modules.sessions.service.ingest import claude_code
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
        assert data["by_project"][0]["key"] == "/work/proj"
        assert data["by_model"][0]["sessions"] == 2
        assert data["previous"]["requests"] == 0
        assert data["runs"]["runs"] == 0
        assert data["inbox"]["by_kind"] == []
        assert data["decisions"]["open"] == 0
        assert data["top_sessions"][0]["share"] == 0.75
        assert len(data["daily"]) == 1


def test_period_starts_at_local_midnight():
    start = period_start(7, date(2026, 11, 27))
    assert start.tzinfo == UTC
    assert start.astimezone().replace(tzinfo=None) == datetime(2026, 11, 21)
