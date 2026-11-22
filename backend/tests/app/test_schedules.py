"""Firing schedules on SQLite through the bus: the schedule fires, then tasks queues the run (or records it as failed)."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from sqlalchemy import select

from charles.app.bootstrap import bootstrap
from charles.app.schedules import run_due_schedules
from charles.modules.agents.domain.model import Agent
from charles.modules.providers.domain.model import Provider
from charles.modules.schedules.domain.model import Schedule
from charles.modules.tasks.domain.model import Task
from tests.interfaces.rest.schedules.test_api import make_agent
from tests.interfaces.rest.schedules.test_api import runs_of
from tests.utils.settings import allow_folders

T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


def run_due(database, at):
    return run_due_schedules(database, bootstrap(database), at)


class TestRunner:
    def make(self, client, database, folders, agent=None, **kw):
        if folders:
            allow_folders(database, folders)
        agent_id = make_agent(client, **(agent or {}))
        body = {"agent_id": agent_id, "every_minutes": 60}
        schedule_id = client.post("/api/schedules", json=body | kw).json()["id"]
        with database.session() as db:
            db.get(Schedule, schedule_id).next_run_at = T0
        return schedule_id

    def next_at(self, database, schedule_id):
        with database.session() as db:
            value = db.get(Schedule, schedule_id).next_run_at
            return value.replace(tzinfo=UTC) if value else None

    def test_fires_in_first_folder_across_the_workspace_then_skips_while_running(self, client, database, tmp_path):
        first, second = tmp_path / "a", tmp_path / "b"
        sid = self.make(
            client, database, [first, second], agent={"model": "anthropic/claude-x", "allowed_tools": ["Bash(git:*)"]}
        )
        assert run_due(database, T0 - timedelta(minutes=1)) == 0
        assert run_due(database, T0 + timedelta(minutes=2)) == 1
        scope = f"You may work across the git repositories in all workspace folders: {first}, {second}."
        assert runs_of(database, sid) == [("Triage (scheduled)", "queued", f"Triage the issues\n\n{scope}", "pi", None)]
        with database.session() as db:
            task = db.scalar(select(Task).where(Task.schedule_id == sid))
            assert (task.project_dir, task.model, task.allowed_tools) == (
                str(first),
                "anthropic/claude-x",
                ["Bash(git:*)"],
            )
            assert (task.prompt_id, task.prompt_version) == (db.get(Agent, task.agent_id).prompt_id, 1)
        assert self.next_at(database, sid) == T0 + timedelta(hours=1)
        listed = client.get("/api/schedules").json()[0]
        assert (listed["last_run"]["status"], listed["runs"], listed["failed_runs"]) == ("queued", 1, 0)
        with database.session() as db:  # a failed run counts apart
            failed = Task(
                title="x",
                prompt="x",
                project_dir="/x",
                cli="pi",
                status="failed",
                schedule_id=sid,
                created_at=T0,
                updated_at=T0,
            )
            db.add(failed)
        listed = client.get("/api/schedules").json()[0]
        assert (listed["runs"], listed["failed_runs"]) == (2, 1)
        with database.session() as db:
            db.delete(db.scalars(select(Task).where(Task.schedule_id == sid, Task.status == "failed")).one())
        # still queued at the next time: skipped, not made up later
        assert run_due(database, T0 + timedelta(hours=1)) == 1
        assert len(runs_of(database, sid)) == 1
        assert self.next_at(database, sid) == T0 + timedelta(hours=2)

    def test_no_workspace_folder_skips_the_time(self, client, database, caplog):
        sid = self.make(client, database, [])
        assert run_due(database, T0) == 1
        assert runs_of(database, sid) == []
        assert "no workspace folder" in caplog.text
        assert self.next_at(database, sid) == T0 + timedelta(hours=1)

    def test_paused_schedules_never_fire(self, client, database, tmp_path):
        sid = self.make(client, database, [tmp_path], enabled=False)
        assert run_due(database, T0 + timedelta(hours=1)) == 0
        assert runs_of(database, sid) == []

    def test_failure_is_recorded_as_a_failed_run(self, client, database, tmp_path):
        sid = self.make(client, database, [tmp_path])
        with database.session() as db:
            db.get(Agent, db.get(Schedule, sid).agent_id).cli = "gone"
        assert run_due(database, T0) == 1
        [(title, status, _, cli, result)] = runs_of(database, sid)
        assert (title, status, cli) == ("Triage (scheduled)", "failed", "gone")
        assert "Charles can start" in result
        with database.session() as db:
            task = db.scalar(select(Task).where(Task.schedule_id == sid))
            assert (task.prompt_id, task.prompt_version) == (db.get(Agent, task.agent_id).prompt_id, 1)
        assert self.next_at(database, sid) == T0 + timedelta(hours=1)

    def test_failed_run_records_what_a_queued_run_would(self, client, database, tmp_path):
        sid = self.make(client, database, [tmp_path], agent={"allowed_tools": ["Bash(git:*)"]})
        with database.session() as db:  # the app registered the catalog providers: turn on the Docs one
            docs = db.scalars(select(Provider).where(Provider.kind == "notion_docs")).one()
            docs.config = {"root_page_id": "r", "root_page_url": "https://n/r", "root_page_title": "Docs"}
            docs.status, docs.enabled = {"installed": True, "authenticated": True}, True
            db.get(Agent, db.get(Schedule, sid).agent_id).cli = "gone"
        assert run_due(database, T0) == 1
        with database.session() as db:
            task = db.scalar(select(Task).where(Task.schedule_id == sid))
            assert (task.status, task.allowed_tools) == ("failed", ["Bash(git:*)"])
            assert task.prompt.endswith("Project documentation (Notion, readable with the ntn CLI): Docs https://n/r")
