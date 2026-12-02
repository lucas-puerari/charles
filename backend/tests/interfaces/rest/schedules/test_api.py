from sqlalchemy import select

from charles.modules.tasks.domain.model import Task
from tests.conftest import allow_workspace
from tests.conftest import make_prompt


def runs_of(database, schedule_id):
    with database.session() as db:
        query = select(Task).where(Task.schedule_id == schedule_id)
        return [(t.title, t.status, t.prompt, t.cli, t.result) for t in db.scalars(query)]


def make_agent(client, **kw):
    agent = {"name": "Triage", "cli": "pi", "prompt_id": make_prompt(client)} | kw
    return client.post("/api/agents", json=agent).json()["id"]


class TestApi:
    def test_crud_and_nothing_runs_on_create(self, client, database):
        agent_id = make_agent(client)
        body = {"agent_id": agent_id, "every_minutes": 30}
        created = client.post("/api/schedules", json=body)
        assert created.status_code == 201
        s = created.json()
        assert s["agent_name"] == "Triage"
        assert "project_dir" not in s
        assert "instructions" not in s
        assert s["next_run_at"] is not None
        assert (s["last_run"], s["runs"], s["failed_runs"]) == (None, 0, 0)
        assert runs_of(database, s["id"]) == []
        assert [x["id"] for x in client.get("/api/schedules").json()] == [s["id"]]

        daily = {**body, "every_minutes": None, "daily_at": "02:00"}
        updated = client.put(f"/api/schedules/{s['id']}", json=daily)
        assert updated.status_code == 200
        assert updated.json()["daily_at"] == "02:00"
        paused = client.put(f"/api/schedules/{s['id']}", json={**daily, "enabled": False})
        assert paused.json()["next_run_at"] is None

        assert client.delete(f"/api/schedules/{s['id']}").status_code == 204
        assert client.get("/api/schedules").json() == []
        assert client.delete(f"/api/schedules/{s['id']}").status_code == 404
        assert client.put(f"/api/schedules/{s['id']}", json=body).status_code == 404

    def test_active_hours_round_trip(self, client):
        agent_id = make_agent(client)
        body = {"agent_id": agent_id, "every_minutes": 15}
        plain = client.post("/api/schedules", json=body).json()
        assert (plain["active_from"], plain["active_to"], plain["weekdays_only"]) == (None, None, False)
        window = {"active_from": "07:00", "active_to": "20:00", "weekdays_only": True}
        updated = client.put(f"/api/schedules/{plain['id']}", json=body | window).json()
        assert (updated["active_from"], updated["active_to"], updated["weekdays_only"]) == ("07:00", "20:00", True)
        assert client.get("/api/schedules").json()[0]["active_from"] == "07:00"
        daily = body | window | {"every_minutes": None, "daily_at": "09:00"}
        refused = client.put(f"/api/schedules/{plain['id']}", json=daily)
        assert (refused.status_code, refused.json()["detail"]) == (400, "Active hours apply only to an interval")
        overnight = body | {"active_from": "20:00", "active_to": "07:00"}
        assert client.post("/api/schedules", json=overnight).status_code == 400

    def test_max_run_minutes_round_trip(self, client):
        body = {"agent_id": make_agent(client), "every_minutes": 15}
        plain = client.post("/api/schedules", json=body).json()
        assert plain["max_run_minutes"] is None
        updated = client.put(f"/api/schedules/{plain['id']}", json=body | {"max_run_minutes": 90}).json()
        assert updated["max_run_minutes"] == 90
        refused = client.put(f"/api/schedules/{plain['id']}", json=body | {"max_run_minutes": 2})
        assert refused.status_code == 400

    def test_change_command_round_trip(self, client):
        agent_id = make_agent(client)
        body = {"agent_id": agent_id, "every_minutes": 15}
        plain = client.post("/api/schedules", json=body).json()
        assert (plain["change_command"], plain["fired_at"], plain["skipped_at"]) == (None, None, None)
        command = "glab api 'projects/1/merge_requests?state=opened'"
        updated = client.put(f"/api/schedules/{plain['id']}", json=body | {"change_command": f" {command} "}).json()
        assert updated["change_command"] == command
        assert "change_key" not in updated
        assert client.get("/api/schedules").json()[0]["change_command"] == command
        blank = client.put(f"/api/schedules/{plain['id']}", json=body | {"change_command": "  "}).json()
        assert blank["change_command"] is None
        too_long = client.put(f"/api/schedules/{plain['id']}", json=body | {"change_command": "x" * 1001})
        assert too_long.status_code == 422

    def test_validation(self, client):
        agent_id = make_agent(client)
        body = {"agent_id": agent_id, "every_minutes": 30}
        assert client.post("/api/schedules", json={**body, "agent_id": 999}).status_code == 404
        assert client.post("/api/schedules", json={**body, "every_minutes": None}).status_code == 400
        assert client.post("/api/schedules", json={**body, "every_minutes": 1}).status_code == 400
        assert client.post("/api/schedules", json=body).status_code == 201  # no workspace needed to schedule

    def test_runs_now_once_paused_or_not_without_moving_its_time(self, client, database, tmp_path):
        agent_id = make_agent(client)
        body = {"agent_id": agent_id, "daily_at": "02:00", "enabled": False}
        s = client.post("/api/schedules", json=body).json()
        refused = client.post(f"/api/schedules/{s['id']}/run")
        assert (refused.status_code, refused.json()["detail"]) == (
            400,
            "Cannot run it now: no workspace folder is set up",
        )
        allow_workspace(database, str(tmp_path))
        ran = client.post(f"/api/schedules/{s['id']}/run")
        assert ran.status_code == 200
        assert (ran.json()["next_run_at"], ran.json()["runs"]) == (None, 1)  # still paused; one run
        assert runs_of(database, s["id"])[0][:2] == ("Triage (manual)", "queued")
        again = client.post(f"/api/schedules/{s['id']}/run")  # the first one has not ended
        assert again.status_code == 409
        assert "still running or queued" in again.json()["detail"]
        assert client.post("/api/schedules/999/run").status_code == 404

    def test_deleting_the_agent_deletes_its_schedules(self, client):
        agent_id = make_agent(client)
        client.post("/api/schedules", json={"agent_id": agent_id, "daily_at": "09:00"})
        assert client.delete(f"/api/agents/{agent_id}").status_code == 204
        assert client.get("/api/schedules").json() == []
