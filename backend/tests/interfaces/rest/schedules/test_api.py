from sqlalchemy import select

from charles.modules.tasks.domain.model import Task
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

    def test_validation(self, client):
        agent_id = make_agent(client)
        body = {"agent_id": agent_id, "every_minutes": 30}
        assert client.post("/api/schedules", json={**body, "agent_id": 999}).status_code == 404
        assert client.post("/api/schedules", json={**body, "every_minutes": None}).status_code == 400
        assert client.post("/api/schedules", json={**body, "every_minutes": 1}).status_code == 400
        assert client.post("/api/schedules", json=body).status_code == 201  # no workspace needed to schedule

    def test_deleting_the_agent_deletes_its_schedules(self, client):
        agent_id = make_agent(client)
        client.post("/api/schedules", json={"agent_id": agent_id, "daily_at": "09:00"})
        assert client.delete(f"/api/agents/{agent_id}").status_code == 204
        assert client.get("/api/schedules").json() == []
