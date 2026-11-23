"""Prompts API."""

from unittest.mock import ANY

from tests.conftest import make_prompt

SEEDED = 9  # one per item kind a session can start from (migration 0014)


def mine(client):
    """The prompts a test made: the seeded session prompts left out."""
    return [p for p in client.get("/api/prompts").json() if not p["use_for"]]


def test_crud(client):
    created = client.post("/api/prompts", json={"name": " Review ", "body": "You review MRs"})
    assert created.status_code == 201
    prompt = created.json()
    assert (prompt["name"], prompt["body"], prompt["used_by"], prompt["use_for"]) == (
        "Review",
        "You review MRs",
        [],
        None,
    )
    updated = client.put(f"/api/prompts/{prompt['id']}", json={"name": "Review watch", "body": "Review every MR"})
    assert updated.status_code == 200
    assert (updated.json()["name"], updated.json()["body"]) == ("Review watch", "Review every MR")
    assert [p["name"] for p in mine(client)] == ["Review watch"]
    assert client.get(f"/api/prompts/{prompt['id']}").json() == updated.json()
    assert client.delete(f"/api/prompts/{prompt['id']}").status_code == 204
    assert mine(client) == []
    assert client.delete(f"/api/prompts/{prompt['id']}").status_code == 404
    assert client.put(f"/api/prompts/{prompt['id']}", json={"name": "x", "body": "y"}).status_code == 404


def test_validation(client):
    assert client.post("/api/prompts", json={"name": "  ", "body": "text"}).status_code == 400
    assert client.post("/api/prompts", json={"name": "Review", "body": "  "}).status_code == 400
    assert client.post("/api/prompts", json={"name": "Review", "body": "x" * 20001}).status_code == 422
    make_prompt(client, name="Review")
    assert client.post("/api/prompts", json={"name": "Review", "body": "again"}).status_code == 409


def test_in_use_cannot_be_deleted(client):
    prompt_id = make_prompt(client)
    for name in ("Zed", "Alpha"):
        client.post("/api/agents", json={"name": name, "cli": "claude", "prompt_id": prompt_id})
    assert mine(client)[0]["used_by"] == ["Alpha", "Zed"]
    refused = client.delete(f"/api/prompts/{prompt_id}")
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Used by Alpha, Zed: give them another prompt first"


def test_a_shared_block_lists_who_includes_it_and_cannot_go(client):
    shell = client.post("/api/prompts", json={"name": "Shared: shell", "body": "zsh on macOS"}).json()
    assert shell["included_by"] == []
    client.post("/api/prompts", json={"name": "Reviewer rules", "body": "{{> Shared: shell}}\nReview."})
    listed = {p["name"]: p for p in client.get("/api/prompts").json()}
    assert listed["Shared: shell"]["included_by"] == ["Reviewer rules"]
    gone = client.delete(f"/api/prompts/{shell['id']}")
    assert (gone.status_code, gone.json()["detail"]) == (409, "Included by Reviewer rules: remove the includes first")


def test_session_prompts_are_seeded_one_per_kind(client):
    seeded = {p["use_for"]: p for p in client.get("/api/prompts").json() if p["use_for"]}
    assert len(seeded) == SEEDED
    assert (
        seeded["review_requested"]["body"] == 'Review the merge request {{url}} ("{{title}}") and report your findings.'
    )
    assert seeded["notion_comment"]["name"] == "Answer a Notion comment"


def test_revisions_and_restore(client):
    created = client.post("/api/prompts", json={"name": "First", "body": "One"}).json()
    prompt_id = created["id"]
    path = f"/api/prompts/{prompt_id}"
    assert created["version"] == 1
    updated = client.put(path, json={"name": "First", "body": "Two"}).json()
    assert updated["version"] == 2
    renamed = client.put(path, json={"name": "Second", "body": "Two"}).json()
    assert renamed["version"] == 3
    moved = client.put(path, json={"name": "Second", "body": "Two", "use_for": "checks_failed"}).json()
    assert moved["version"] == 3
    history = client.get(f"{path}/revisions").json()
    assert [(r["version"], r["name"], r["body"]) for r in history] == [
        (3, "Second", "Two"),
        (2, "First", "Two"),
        (1, "First", "One"),
    ]
    assert history[1] == {"version": 2, "name": "First", "body": "Two", "reason": None, "created_at": ANY}
    assert history[0]["created_at"]
    restored = client.post(f"{path}/revisions/1/restore").json()
    assert (restored["version"], restored["name"], restored["body"], restored["use_for"]) == (
        4,
        "First",
        "One",
        "checks_failed",
    )
    assert client.get(f"{path}/revisions").json()[0]["reason"] == "Restored version 1"
    assert client.post(f"{path}/revisions/1/restore").json()["version"] == 5
    assert client.post(f"{path}/revisions/999/restore").status_code == 404
    assert client.get("/api/prompts/999/revisions").status_code == 404
    assert client.post("/api/prompts/999/revisions/1/restore").status_code == 404
    make_prompt(client, name="Second")
    assert client.post(f"{path}/revisions/3/restore").status_code == 409


def test_use_for_moves_between_prompts(client):
    seeded = next(p for p in client.get("/api/prompts").json() if p["use_for"] == "checks_failed")
    mine_id = client.post(
        "/api/prompts", json={"name": "Fix CI my way", "body": "Fix {{url}}", "use_for": "checks_failed"}
    ).json()["id"]
    by_id = {p["id"]: p for p in client.get("/api/prompts").json()}
    assert (by_id[mine_id]["use_for"], by_id[seeded["id"]]["use_for"]) == ("checks_failed", None)
    # saving it again keeps it; clearing it frees the kind
    again = client.put(
        f"/api/prompts/{mine_id}", json={"name": "Fix CI my way", "body": "Fix it", "use_for": "checks_failed"}
    )
    assert again.json()["use_for"] == "checks_failed"
    cleared = client.put(f"/api/prompts/{mine_id}", json={"name": "Fix CI my way", "body": "Fix it", "use_for": ""})
    assert cleared.json()["use_for"] is None
    bad = client.post("/api/prompts", json={"name": "X", "body": "y", "use_for": "nonsense"})
    assert bad.status_code == 400
