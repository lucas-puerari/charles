from datetime import UTC
from datetime import datetime

from charles.app.bootstrap import bootstrap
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
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        data = client.get("/api/insights?days=30").json()
        assert data["totals"]["sessions"] == 2
        assert data["totals"]["cache_read"] == 400
        assert data["by_cli"][0]["key"] == "claude"
        assert data["by_project"][0]["key"] == "/work/proj"
        assert data["top_sessions"][0]["share"] == 0.75
        assert len(data["daily"]) == 1
