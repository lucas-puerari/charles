"""Agents API: create, replace, delete, validation, and how runs use an agent."""

from sqlalchemy import select

from charles.modules.tasks.domain.model import Task
from tests.conftest import allow_workspace
from tests.conftest import make_prompt


def body(prompt_id: int, **kw):
    return {"name": "Triage", "cli": "claude", "prompt_id": prompt_id} | kw


def test_crud(client):
    prompt_id = make_prompt(client)
    other_id = make_prompt(client, name="Nightly prompt", body="Check deps")
    created = client.post("/api/agents", json=body(prompt_id))
    assert created.status_code == 201
    agent = created.json()
    assert (agent["prompt_id"], agent["prompt_name"]) == (prompt_id, "Triage prompt")
    assert [a["name"] for a in client.get("/api/agents").json()] == ["Triage"]
    updated = client.put(f"/api/agents/{agent['id']}", json=body(other_id, name=" Nightly ", cli="pi"))
    assert updated.status_code == 200
    assert (updated.json()["name"], updated.json()["cli"], updated.json()["prompt_name"]) == (
        "Nightly",
        "pi",
        "Nightly prompt",
    )
    assert client.delete(f"/api/agents/{agent['id']}").status_code == 204
    assert client.get("/api/agents").json() == []
    assert client.delete(f"/api/agents/{agent['id']}").status_code == 404
    assert client.put(f"/api/agents/{agent['id']}", json=body(prompt_id)).status_code == 404


def test_validation(client):
    prompt_id = make_prompt(client)
    assert client.post("/api/agents", json=body(prompt_id, cli="other")).status_code == 400
    assert client.post("/api/agents", json=body(prompt_id, name="  ")).status_code == 400
    assert client.post("/api/agents", json={"name": "Triage", "cli": "claude"}).status_code == 422
    assert client.post("/api/agents", json=body(999)).status_code == 404
    assert client.post("/api/agents", json=body(prompt_id)).status_code == 201
    assert client.post("/api/agents", json=body(prompt_id)).status_code == 409


def test_session_with_agent_uses_current_prompt_text(client, database, tmp_path):
    allow_workspace(database, tmp_path)
    prompt_id = make_prompt(client)
    agent = client.post("/api/agents", json=body(prompt_id)).json()
    run = {"title": "Fix", "prompt": "fix #2", "project_dir": str(tmp_path), "cli": "claude"}
    started = client.post("/api/runs", json={**run, "agent_id": agent["id"]})
    assert started.status_code == 201
    assert started.json()["agent_id"] == agent["id"]
    client.put(f"/api/prompts/{prompt_id}", json={"name": "Triage prompt", "body": "Triage harder"})
    assert client.post("/api/runs", json={**run, "agent_id": agent["id"]}).status_code == 201
    with database.session() as db:
        assert list(db.scalars(select(Task.prompt).order_by(Task.id))) == [
            "Triage the issues\n\nfix #2",
            "Triage harder\n\nfix #2",
        ]
    assert client.post("/api/runs", json={**run, "agent_id": 999}).status_code == 404


def test_model_is_optional_trimmed_and_validated(client):
    prompt_id = make_prompt(client)
    created = client.post("/api/agents", json=body(prompt_id, model="  opus "))
    assert created.status_code == 201
    agent = created.json()
    assert agent["model"] == "opus"
    cleared = client.put(f"/api/agents/{agent['id']}", json=body(prompt_id, model="   "))
    assert cleared.json()["model"] is None
    assert client.put(f"/api/agents/{agent['id']}", json=body(prompt_id)).json()["model"] is None
    for bad in ("--dangerously-skip-permissions", "two words"):
        assert client.put(f"/api/agents/{agent['id']}", json=body(prompt_id, model=bad)).status_code == 400
    assert client.put(f"/api/agents/{agent['id']}", json=body(prompt_id, model="x" * 201)).status_code == 422


def test_run_takes_the_agent_model_only_for_the_agent_cli(client, database, tmp_path):
    allow_workspace(database, tmp_path)
    agent = client.post("/api/agents", json=body(make_prompt(client), model="opus")).json()
    run = {"title": "Fix", "prompt": "fix #2", "project_dir": str(tmp_path), "agent_id": agent["id"]}
    for extra in (
        {"cli": "claude"},
        {"cli": "claude", "model": "haiku"},
        {"cli": "pi"},
        {"cli": "pi", "model": "openai/gpt-x"},
        {"cli": "claude", "agent_id": None},
    ):
        assert client.post("/api/runs", json=run | extra).status_code == 201
    with database.session() as db:
        assert list(db.scalars(select(Task.model).order_by(Task.id))) == ["opus", "haiku", None, "openai/gpt-x", None]


def test_effort_is_validated_per_cli_and_carried_to_runs(client, database, tmp_path):
    allow_workspace(database, tmp_path)
    prompt_id = make_prompt(client)
    assert client.post("/api/agents", json=body(prompt_id, effort="off")).status_code == 400  # not a claude level
    agent = client.post("/api/agents", json=body(prompt_id, effort=" high ")).json()
    assert agent["effort"] == "high"
    run = {"title": "Fix", "prompt": "fix #2", "project_dir": str(tmp_path), "agent_id": agent["id"]}
    for extra in ({"cli": "claude"}, {"cli": "claude", "effort": "max"}, {"cli": "pi"}, {"cli": "pi", "effort": "off"}):
        assert client.post("/api/runs", json=run | extra).status_code == 201
    assert client.post("/api/runs", json=run | {"cli": "pi", "effort": "huge"}).status_code == 400
    with database.session() as db:
        assert list(db.scalars(select(Task.effort).order_by(Task.id))) == ["high", "max", None, "off"]
    tools = ["Bash(glab api:*)", "Bash(git:*)"]
    agent = client.put(f"/api/agents/{agent['id']}", json=body(prompt_id, effort="high", allowed_tools=tools)).json()
    assert agent["allowed_tools"] == tools
    assert client.put(f"/api/agents/{agent['id']}", json=body(prompt_id, allowed_tools=["a,b"])).status_code == 400
    assert client.post("/api/runs", json=run | {"cli": "claude"}).status_code == 201  # the agent's CLI: its rules
    assert client.post("/api/runs", json=run | {"cli": "pi"}).status_code == 201  # another CLI: none
    with database.session() as db:
        assert [t.allowed_tools for t in db.scalars(select(Task).order_by(Task.id))][-2:] == [tools, []]
    levels = {e["cli"]: e for e in client.get("/api/runs/efforts").json()}
    assert levels["claude"] == {"cli": "claude", "levels": ["low", "medium", "high", "xhigh", "max"], "custom": False}
    assert levels["opencode"]["custom"]
