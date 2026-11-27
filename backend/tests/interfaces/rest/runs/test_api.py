from sqlalchemy import select

from charles.integrations.agent_cli import rules as cli_rules
from charles.modules.tasks.domain.model import Task
from tests.conftest import allow_workspace
from tests.conftest import make_prompt
from tests.interfaces.rest.inbox.test_api import seed


def test_start_session_from_item(client, database, tmp_path):
    seed(client, database)
    item = client.get("/api/inbox").json()["items"][0]
    assert item["run"] is None
    body = {
        "title": "Fix",
        "prompt": "fix it",
        "project_dir": str(tmp_path),
        "cli": "claude",
        "source_item_id": item["id"],
    }
    allow_workspace(database, tmp_path)
    run = client.post("/api/runs", json=body)
    assert run.status_code == 201
    assert run.json()["status"] == "queued"
    assigned = next(p for p in client.get("/api/prompts").json() if p["use_for"] == item["kind"])
    assert (run.json()["prompt_id"], run.json()["prompt_version"]) == (assigned["id"], 1)
    listed = {i["id"]: i for i in client.get("/api/inbox").json()["items"]}
    assert listed[item["id"]]["run"]["id"] == run.json()["id"]
    assert client.post("/api/runs", json={**body, "source_item_id": 999}).status_code == 404
    assert client.post("/api/runs", json={**body, "cli": "other"}).status_code == 400
    assert set(client.get("/api/runs/clis").json()) == {"claude", "codex", "opencode", "pi"}
    no_item = client.post("/api/runs", json={k: v for k, v in body.items() if k != "source_item_id"})
    assert no_item.status_code == 201
    assert (no_item.json()["prompt_id"], no_item.json()["prompt_version"]) == (None, None)
    prompt_id = make_prompt(client, name="Agent instructions")
    agent_id = client.post("/api/agents", json={"name": "Worker", "cli": "claude", "prompt_id": prompt_id}).json()["id"]
    client.put(f"/api/prompts/{prompt_id}", json={"name": "Agent instructions", "body": "Updated"})
    with_agent = client.post("/api/runs", json={**body, "agent_id": agent_id}).json()
    assert (with_agent["prompt_id"], with_agent["prompt_version"]) == (prompt_id, 2)


def test_a_run_gets_its_prompt_with_the_includes_expanded(client, database, tmp_path):
    allow_workspace(database, tmp_path)
    make_prompt(client, name="Shell rules", body="zsh on macOS: one command per call.")
    agent_prompt = make_prompt(client, name="Worker rules", body="{{> Shell rules}}\nWork carefully.")
    agent_id = client.post("/api/agents", json={"name": "Worker", "cli": "claude", "prompt_id": agent_prompt}).json()[
        "id"
    ]
    body = {"title": "Fix", "prompt": "Fix it. {{> Shell rules}}", "project_dir": str(tmp_path), "cli": "claude"}
    run = client.post("/api/runs", json={**body, "agent_id": agent_id})
    assert run.status_code == 201
    with database.session() as db:
        prompt = db.get(Task, run.json()["id"]).prompt
    assert "{{>" not in prompt
    assert prompt.count("zsh on macOS: one command per call.") == 2  # the agent's and the instructions'
    refused = client.post("/api/runs", json={**body, "prompt": "{{> Nope}}"})
    assert (refused.status_code, refused.json()["detail"]) == (400, "{{> Nope}}: no prompt is called 'Nope'")
    rename = client.put(f"/api/prompts/{agent_prompt}", json={"name": "Worker rules", "body": "{{> Gone}}"})
    assert rename.status_code == 400


def test_inbox_run_gets_default_tools_to_publish(client, database, tmp_path):
    seed(client, database)
    item = client.get("/api/inbox").json()["items"][0]
    allow_workspace(database, tmp_path)
    body = {"title": "Fix", "prompt": "fix it", "project_dir": str(tmp_path), "source_item_id": item["id"]}
    prompt_id = make_prompt(client, name="Agent instructions")
    rules = ["Bash(git:*)"]
    agent_id = client.post(
        "/api/agents", json={"name": "Worker", "cli": "claude", "prompt_id": prompt_id, "allowed_tools": rules}
    ).json()["id"]
    runs = [
        {"cli": "claude"},  # inbox item, no agent: the defaults
        {"cli": "pi"},  # no permission prompts: nothing to pre-approve
        {"cli": "claude", "source_item_id": None},  # not from the inbox: nothing
        {"cli": "claude", "agent_id": agent_id},  # the agent's rules win
    ]
    for extra in runs:
        assert client.post("/api/runs", json=body | extra).status_code == 201
    with database.session() as db:
        got = [t.allowed_tools for t in db.scalars(select(Task).order_by(Task.id))][-4:]
    # GitLab is on: its CLI's rule comes after git; GitHub is not, so ``gh api`` is never granted.
    with_gitlab = ["Bash(git:*)", "Bash(glab api:*)", *cli_rules.INBOX_RUN_TOOLS[1:]]
    assert got == [with_gitlab, [], [], rules]


def test_disabled_cli_is_not_offered_nor_started(client, settings, tmp_path, database, monkeypatch):
    monkeypatch.setattr("charles.integrations.agent_cli.status.configured", lambda *_a: False)
    allow_workspace(database, tmp_path)  # written first: it replaces the stored workspace
    off = {s["cli"]: s for s in client.put("/api/runs/clis/pi", json={"enabled": False}).json()}
    assert off["pi"] == {"cli": "pi", "enabled": False, "installed": False, "configured": False, "path": None}
    assert off["claude"]["enabled"]
    assert client.put("/api/runs/clis/gemini", json={"enabled": False}).status_code == 404
    assert set(client.get("/api/runs/clis").json()) == {"claude", "codex", "opencode"}
    assert {s["cli"] for s in client.get("/api/runs/cli-status").json() if s["enabled"]} == {
        "claude",
        "codex",
        "opencode",
    }
    assert {e["cli"] for e in client.get("/api/runs/efforts").json()} == {"claude", "codex", "opencode"}
    assert client.get("/api/runs/models", params={"cli": "pi"}).status_code == 400
    body = {"title": "Fix", "prompt": "fix it", "project_dir": str(tmp_path), "cli": "pi"}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 400
    assert "pi is turned off in Charles" in r.text
    client.put("/api/runs/clis/pi", json={"enabled": True})
    assert "pi" in client.get("/api/runs/clis").json()
