"""Firing schedules on SQLite through the bus: the schedule fires, then tasks queues the run (or records it as failed)."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta
import hashlib
import subprocess

import pytest
from sqlalchemy import select

from charles.app import schedules as schedules_app
from charles.app.bootstrap import bootstrap
from charles.app.schedules import run_due_schedules
from charles.modules.agents.domain.model import Agent
from charles.modules.prompts.domain.model import Prompt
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
            client,
            database,
            [first, second],
            agent={"model": "anthropic/claude-x", "allowed_tools": ["Bash(git:*)"]},
            max_run_minutes=45,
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
            assert task.max_run_minutes == 45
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


class FakeRun:
    """``subprocess.run`` for the change checks: answers ``outcome`` and keeps each call."""

    def __init__(self, outcome) -> None:
        self.outcome, self.calls = outcome, []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def done(stdout=b"", returncode=0, stderr=b""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class TestChangeKey:
    def test_fingerprints_what_the_command_prints(self, monkeypatch):
        fake = FakeRun(done(b'[{"sha": "abc"}]\n'))
        monkeypatch.setattr(schedules_app.subprocess, "run", fake)
        assert schedules_app.change_key(4, "glab api mrs", "/w") == hashlib.sha256(b'[{"sha": "abc"}]\n').hexdigest()
        [(argv, kw)] = fake.calls
        assert argv == ["/bin/sh", "-c", "glab api mrs"]
        assert (kw["cwd"], kw["timeout"], kw["input"], kw["check"]) == ("/w", 60, b"", False)

    @pytest.mark.parametrize(
        ("outcome", "said"),
        [
            (done(returncode=1, stderr=b"warn\n401 Unauthorized\n"), "failed (exit code 1: 401 Unauthorized)"),
            (done(b"partial", returncode=2), "failed (exit code 2)"),
            (done(b" \n"), "printed nothing"),
            (subprocess.TimeoutExpired(["/bin/sh"], 60), "could not run (Command '['/bin/sh']' timed out"),
            (OSError("no such directory"), "could not run (no such directory)"),
        ],
    )
    def test_any_failure_is_unknown_and_logged(self, monkeypatch, caplog, outcome, said):
        monkeypatch.setattr(schedules_app.subprocess, "run", FakeRun(outcome))
        assert schedules_app.change_key(4, "glab api mrs", "/w") is None
        assert f"schedule 4: its change check {said}" in caplog.text


class TestRunOnlyWhenSomethingChanged:
    def make(self, client, database, tmp_path, **kw):
        return TestRunner().make(client, database, [tmp_path], change_command="glab api mrs", **kw)

    def finish_runs(self, database, sid, status="done"):
        with database.session() as db:
            for task in db.scalars(select(Task).where(Task.schedule_id == sid)):
                task.status = status

    def test_runs_then_skips_while_nothing_changed_and_runs_again_when_it_does(
        self, client, database, tmp_path, monkeypatch
    ):
        fake = FakeRun(done(b"mr 1 sha a"))
        monkeypatch.setattr(schedules_app.subprocess, "run", fake)
        sid = self.make(client, database, tmp_path)
        assert run_due(database, T0) == 1  # no last run: it runs
        assert len(runs_of(database, sid)) == 1
        assert fake.calls[0][1]["cwd"] == str(tmp_path)
        self.finish_runs(database, sid)
        at = T0 + timedelta(hours=1)
        assert run_due(database, at) == 1
        assert len(runs_of(database, sid)) == 1  # same output after a good run: skipped
        listed = client.get("/api/schedules").json()[0]
        assert (listed["fired_at"], listed["skipped_at"]) == ("2026-03-02T08:00:00Z", "2026-03-02T09:00:00Z")
        assert self.next_at(database, sid) == T0 + timedelta(hours=2)
        fake.outcome = done(b"mr 1 sha b")
        assert run_due(database, T0 + timedelta(hours=2)) == 1
        assert len(runs_of(database, sid)) == 2

    def test_a_failed_last_run_runs_again(self, client, database, tmp_path, monkeypatch):
        monkeypatch.setattr(schedules_app.subprocess, "run", FakeRun(done(b"same")))
        sid = self.make(client, database, tmp_path)
        run_due(database, T0)
        self.finish_runs(database, sid, "failed")
        run_due(database, T0 + timedelta(hours=1))
        assert len(runs_of(database, sid)) == 2

    def test_no_check_while_busy_without_a_workspace_or_an_agent(self, client, database, tmp_path, monkeypatch):
        fake = FakeRun(done(b"same"))
        monkeypatch.setattr(schedules_app.subprocess, "run", fake)
        sid = self.make(client, database, tmp_path)
        run_due(database, T0)  # queued, never finished: busy
        assert len(fake.calls) == 1
        assert run_due(database, T0 + timedelta(hours=1)) == 1
        assert len(fake.calls) == 1
        self.finish_runs(database, sid)
        with database.session() as db:
            agent = db.get(Agent, db.get(Schedule, sid).agent_id)
            db.get(Prompt, agent.prompt_id).body = "{{> Gone}}"  # its prompt cannot expand: no agent run
        run_due(database, T0 + timedelta(hours=2))
        assert len(fake.calls) == 1

    def test_no_check_without_a_workspace_folder(self, client, database, monkeypatch):
        fake = FakeRun(done(b"same"))
        monkeypatch.setattr(schedules_app.subprocess, "run", fake)
        TestRunner().make(client, database, [], change_command="glab api mrs")
        assert run_due(database, T0) == 1
        assert fake.calls == []

    next_at = TestRunner.next_at
