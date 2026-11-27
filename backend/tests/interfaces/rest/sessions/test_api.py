from datetime import UTC
from datetime import datetime
import os

from sqlalchemy.exc import OperationalError

from tests.conftest import add_session


class TestSessions:
    def test_list_and_get(self, client, database):
        add_session(database, online=True, pid=os.getpid(), project_dir="/w/proj", last_event_at=datetime.now(UTC))
        page = client.get("/api/sessions").json()
        assert page["total"] == 1
        (s,) = page["items"]
        assert s["online"]
        assert s["activity"] == "online"
        assert s["resume_command"] == "cd /w/proj && pi --session s1"
        assert s["last_event_at"].endswith(("Z", "+00:00"))
        assert client.get(f"/api/sessions/{s['id']}").json()["cli"] == "pi"

    def test_the_project_filter_is_a_repo_with_its_run_worktrees(self, client, database):
        add_session(database, external_id="a", project_dir="/x/charles")
        add_session(database, external_id="b", project_dir="/x/charles/.charles/worktrees/run-7")
        add_session(database, external_id="c", project_dir="/x/charles-web")
        add_session(database, external_id="d", project_dir="/x/charles/backend")
        add_session(database, external_id="e", project_dir="/x/charles_/.charles/worktrees/run-1")
        ids = [s["external_id"] for s in client.get("/api/sessions?project=/x/charles").json()["items"]]
        assert sorted(ids) == ["a", "b"]
        assert client.get("/api/sessions?project=/x/charles/").json()["total"] == 2

    def test_filters_and_not_found(self, client, database):
        add_session(database, online=True)
        add_session(database, external_id="s2", cli="opencode", status="waiting", project_dir="/w/other")
        assert client.get("/api/sessions?online=true").json()["total"] == 1
        assert client.get("/api/sessions?cli=opencode").json()["total"] == 1
        assert client.get("/api/sessions?status=waiting").json()["total"] == 1
        assert client.get("/api/sessions?project=/w/other").json()["total"] == 1
        r = client.get("/api/sessions/999")
        assert r.status_code == 404
        assert r.json()["code"] == "NOT_FOUND"

    def test_sessions_started_outside_charles_are_hidden(self, client, database):
        outside = add_session(database, external_id="outside", origin="terminal", online=True)
        run = add_session(database, external_id="run", origin="terminal")
        _link_task(database, run, scheduled=False)  # a run linked to it shows it, whatever its origin
        assert [s["external_id"] for s in client.get("/api/sessions").json()["items"]] == ["run"]
        assert client.get(f"/api/sessions/{outside}").status_code == 404
        assert client.get(f"/api/sessions/{outside}/conversation").status_code == 404

    def test_database_errors_map_to_503(self, client, database, monkeypatch):
        from charles.interfaces.rest.sessions.routes import sessions

        def boom(*_a, **_k):
            raise OperationalError("select", {}, Exception("locked"))

        add_session(database)
        monkeypatch.setattr(sessions, "to_out", boom)
        r = client.get("/api/sessions")
        assert r.status_code == 503
        assert r.json()["code"] == "DATABASE_UNAVAILABLE"


def _link_task(database, session_id: int, *, scheduled: bool) -> None:
    """Link a task run to a session, from a schedule or from the inbox."""
    from charles.modules.agents.domain.model import Agent
    from charles.modules.prompts.domain.model import Prompt
    from charles.modules.schedules.domain.model import Schedule
    from charles.modules.tasks.domain.model import Task

    now = datetime.now(UTC)
    with database.session() as db:
        schedule_id = None
        if scheduled:
            prompt_row = Prompt(name=f"p{session_id}", body="b", created_at=now, updated_at=now)
            db.add(prompt_row)
            db.flush()
            agent = Agent(name=f"a{session_id}", cli="claude", prompt_id=prompt_row.id, created_at=now, updated_at=now)
            db.add(agent)
            db.flush()
            schedule = Schedule(agent_id=agent.id, every_minutes=10, created_at=now, updated_at=now)
            db.add(schedule)
            db.flush()
            schedule_id = schedule.id
        db.add(
            Task(
                title="t",
                prompt="p",
                project_dir="/w",
                mode="auto",
                status="done",
                session_id=session_id,
                schedule_id=schedule_id,
                created_at=now,
                updated_at=now,
            )
        )


class TestTriggerAndSource:
    def test_rules_and_filters_agree(self, client, database):
        ids = {
            ("automatic", "internal"): add_session(database, external_id="sched", headless=True),
            ("manual", "internal"): add_session(database, external_id="inbox", origin="charles", headless=True),
            ("automatic", "external"): add_session(database, external_id="sdk", headless=True),
            ("manual", "external"): add_session(database, external_id="term"),
        }
        _link_task(database, ids["automatic", "internal"], scheduled=True)
        _link_task(database, ids["manual", "internal"], scheduled=False)
        listed = client.get("/api/sessions").json()["items"]
        items = {s["id"]: (s["trigger"], s["source"]) for s in listed}
        assert items == {sid: key for key, sid in ids.items()}
        scheduled = {s["id"] for s in listed if s["schedule_id"] is not None}
        assert scheduled == {ids["automatic", "internal"]}  # the session says which schedule started it
        for (trigger, source), sid in ids.items():
            assert client.get(f"/api/sessions/{sid}").json()["trigger"] == trigger
            page = client.get(f"/api/sessions?trigger={trigger}&source={source}").json()
            assert [s["id"] for s in page["items"]] == [sid]
            assert page["total"] == 1
        assert client.get("/api/sessions?source=internal").json()["total"] == 2
        assert client.get("/api/sessions?trigger=manual").json()["total"] == 2

    def test_internal_from_a_task_alone(self, client, database):
        sid = add_session(database, external_id="linked")
        _link_task(database, sid, scheduled=False)
        s = client.get(f"/api/sessions/{sid}").json()
        assert (s["trigger"], s["source"]) == ("manual", "internal")

    def test_invalid_filters(self, client):
        assert client.get("/api/sessions?trigger=sometimes").status_code == 422
        assert client.get("/api/sessions?source=elsewhere").status_code == 422

    def test_task_links_ignores_empty_pages(self, database):
        from charles.modules.sessions.views import task_links

        with database.session() as db:
            assert task_links(db, []) == {}


class TestTerminal:
    """Typing into a session from the console: only one running in Charles' terminal, never one outside it."""

    def test_controllable_and_read_only(self, client, database):
        add_session(database, online=True, pid=1, terminal="charles-pi-1")
        add_session(database, external_id="s2", online=True, pid=2)
        add_session(database, external_id="s3", terminal="charles-pi-3")  # offline: not in it anymore
        by_id = {s["external_id"]: s["controllable"] for s in client.get("/api/sessions").json()["items"]}
        assert by_id == {"s1": True, "s2": False, "s3": False}

    def test_send_and_close(self, client, database, monkeypatch):
        from charles.modules.sessions.service.handlers import command_handlers as handlers

        sent = []
        monkeypatch.setattr(handlers.tmux, "someone_typing", lambda _name: False)
        monkeypatch.setattr(handlers.tmux, "send_keys", lambda name, keys: sent.append((name, keys)))
        monkeypatch.setattr(handlers.tmux, "send_text", lambda name, text: sent.append((name, text)))
        monkeypatch.setattr(handlers.tmux, "close", lambda name: sent.append(("close", name)))
        sid = add_session(database, online=True, pid=1, status="waiting", terminal="charles-pi-1")
        assert client.post(f"/api/sessions/{sid}/input", json={"choice": 2, "text": "why"}).status_code == 204
        assert client.post(f"/api/sessions/{sid}/close").status_code == 204
        assert sent == [("charles-pi-1", ["2"]), ("charles-pi-1", "why"), ("close", "charles-pi-1")]

    def test_refusals(self, client, database):
        read_only = add_session(database, online=True, pid=1, status="waiting")
        r = client.post(f"/api/sessions/{read_only}/input", json={"text": "x"})
        assert (r.status_code, r.json()["code"]) == (409, "INVALID_OPERATION")
        assert "not running" in r.json()["detail"]
        assert client.post(f"/api/sessions/{read_only}/close").status_code == 409
        assert client.post(f"/api/sessions/{read_only}/input", json={"choice": 10}).status_code == 422
        assert client.post(f"/api/sessions/{read_only}/input", json={}).status_code == 400
        assert client.post("/api/sessions/999/input", json={"text": "x"}).status_code == 404


class TestScreen:
    def test_the_screen_and_its_options(self, client, database, monkeypatch):
        from charles.interfaces.rest.sessions.routes import sessions as routes

        lines = [f"line {n}" for n in range(30)]
        monkeypatch.setattr(routes.tmux, "screen", lambda name: "\n".join([*lines, "", "  1. Red", "  2. Blue"]))
        sid = add_session(database, online=True, pid=1, status="waiting", terminal="charles-pi-1")
        body = client.get(f"/api/sessions/{sid}/screen").json()
        assert body["options"] == [
            {"number": 1, "label": "Red", "detail": None},
            {"number": 2, "label": "Blue", "detail": None},
        ]
        assert body["text"].splitlines()[0] == "line 12"  # the last 20 lines that are not blank
        assert body["text"].endswith("  2. Blue")

    def test_refusals(self, client, database, monkeypatch):
        from charles.interfaces.rest.sessions.routes import sessions as routes

        read_only = add_session(database, online=True, pid=1)
        assert client.get(f"/api/sessions/{read_only}/screen").status_code == 409
        assert client.get("/api/sessions/999/screen").status_code == 404

        def gone(_name):
            raise routes.tmux.TerminalError("can't find session")

        monkeypatch.setattr(routes.tmux, "screen", gone)
        sid = add_session(database, external_id="s2", online=True, pid=2, terminal="t")
        r = client.get(f"/api/sessions/{sid}/screen")
        assert (r.status_code, r.json()["detail"]) == (
            409,
            "Charles could not read the session's terminal: can't find session",
        )


class TestChanges:
    """What a session changed in its folder, read with git now."""

    def test_the_files_changed_and_their_diffs(self, client, database, tmp_path):
        from tests.utils.runs import git_repo

        repo = git_repo(tmp_path / "app")
        (repo / "new.txt").write_text("hi\n")
        sid = add_session(database, project_dir=str(repo))
        body = client.get(f"/api/sessions/{sid}/changes").json()
        assert body == {
            "available": True,
            "reason": None,
            "base": "head",
            "truncated": False,
            "files": [
                {
                    "path": "new.txt",
                    "status": "added",
                    "added": 1,
                    "removed": 0,
                    "binary": False,
                    "patch": "@@ -0,0 +1,1 @@\n+hi\n",
                },
            ],
        }

    def test_why_changes_cannot_be_read(self, client, database, tmp_path):
        no_folder = add_session(database, project_dir=None)
        assert client.get(f"/api/sessions/{no_folder}/changes").json()["reason"] == "The session has no folder"
        plain = add_session(database, external_id="s2", project_dir=str(tmp_path))
        body = client.get(f"/api/sessions/{plain}/changes").json()
        assert (body["available"], body["base"], body["files"]) == (False, None, [])
        assert "not in a git repository" in body["reason"]
        assert client.get("/api/sessions/999/changes").status_code == 404


class TestContext:
    """How full a session's context is, against its model's window from the CLIs' catalogs."""

    def test_tokens_and_window(self, client, database, settings):
        import json

        settings.opencode_models.write_text(
            json.dumps({"anthropic": {"models": {"claude-opus-5-5": {"limit": {"context": 200_000}}}}})
        )
        add_session(database, cli="claude", model="claude-opus-5-5", context_tokens=50_000)
        add_session(database, external_id="s2", cli="claude", model="claude-opus-5-5", context_tokens=250_000)
        add_session(database, external_id="s3", model="unknown", context_tokens=10)
        by_id = {
            s["external_id"]: (s["context_tokens"], s["context_window"])
            for s in client.get("/api/sessions").json()["items"]
        }
        # Over the window: the catalog is wrong for this setup, so no window rather than a wrong one.
        assert by_id == {"s1": (50_000, 200_000), "s2": (250_000, None), "s3": (10, None)}
