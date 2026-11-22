"""Providers API: catalog, CLI checks, settings, turning on and syncing, Notion pickers, rate limits."""

import pytest

from charles.integrations import ratelimit
from charles.integrations.notion import client as notion
from charles.integrations.ratelimit import Limit
from charles.integrations.ratelimit import RateLimiter
from charles.modules.providers.domain import catalog
from tests.conftest import CLI_STATE
from tests.conftest import FAKE_ITEMS
from tests.conftest import allow_workspace


@pytest.fixture
def _restore_limiter():
    before = ratelimit.limiter()
    yield
    ratelimit.configure(before)


def cards(client):
    return {p["kind"]: p for c in client.get("/api/providers").json() for p in c["providers"]}


def test_catalog_grouped_by_category(client):
    cats = client.get("/api/providers").json()
    assert [(c["key"], [p["kind"] for p in c["providers"]]) for c in cats] == [
        ("code_host", ["gitlab", "github"]),
        ("tasks", ["notion_tasks"]),
        ("docs", ["notion_docs"]),
    ]
    gl = cards(client)["gitlab"]
    assert gl["cli"] == "glab"
    assert not gl["enabled"]
    assert not gl["active"]
    assert not gl["cli_status"]["installed"]  # not checked yet


def test_cannot_enable_until_cli_ready(client):
    CLI_STATE["gitlab"] = {"installed": False, "authenticated": False}
    client.post("/api/providers/gitlab/check")
    r = client.patch("/api/providers/gitlab", json={"enabled": True})
    assert r.status_code == 409
    assert "Install glab" in r.json()["detail"]
    CLI_STATE["gitlab"] = {"installed": True, "authenticated": False}
    client.post("/api/providers/gitlab/check")
    assert "Log in with glab" in client.patch("/api/providers/gitlab", json={"enabled": True}).json()["detail"]
    CLI_STATE.clear()
    gl = client.post("/api/providers/gitlab/check").json()
    assert gl["cli_status"]["account"] == "gitlab-user"
    FAKE_ITEMS["gitlab"] = [{"kind": "review_requested", "ref": "g/p!1", "title": "Review me"}]
    on = client.patch("/api/providers/gitlab", json={"enabled": True, "poll_seconds": 300}).json()
    assert on["active"]
    assert on["open_items"] == 1  # synced right away
    assert on["poll_seconds"] == 300
    assert client.post("/api/providers/gitlab/sync").json()["last_error"] is None
    off = client.patch("/api/providers/gitlab", json={"enabled": False}).json()
    assert not off["active"]


def test_notion_needs_database_and_statuses(client):
    client.post("/api/providers/notion_tasks/check")
    r = client.patch("/api/providers/notion_tasks", json={"enabled": True})
    assert r.status_code == 409
    assert "task database" in r.json()["detail"]
    config = {"source_id": "ds1", "source_title": "Tasks", "statuses": ["To do"], "status_property": "Status"}
    r = client.patch("/api/providers/notion_tasks", json={"config": config, "enabled": True})
    assert r.status_code == 409
    assert "assigned to" in r.json()["detail"]
    config["assignee_property"] = "Owner"
    on = client.patch("/api/providers/notion_tasks", json={"config": config, "enabled": True}).json()
    assert on["active"]
    assert on["config_problem"] is None
    bad = client.patch("/api/providers/notion_tasks", json={"config": {"token": "x"}})
    assert bad.status_code == 409
    assert "Unknown settings" in bad.json()["detail"]


def test_gitlab_host_change_rechecks(client):
    client.post("/api/providers/gitlab/check")
    assert cards(client)["gitlab"]["cli_status"]["hosts"] == ["gitlab.example"]
    CLI_STATE["gitlab"] = {"authenticated": False}
    out = client.patch("/api/providers/gitlab", json={"config": {"host": "other.example"}}).json()
    assert not out["cli_status"]["authenticated"]


def test_unknown_provider(client):
    assert client.post("/api/providers/jira/check").status_code == 404
    assert client.patch("/api/providers/jira", json={}).status_code == 404
    assert client.post("/api/providers/jira/sync").status_code == 404


def test_notion_pickers(client, monkeypatch):
    monkeypatch.setattr(notion, "list_sources", lambda: [{"id": "ds1", "title": "Tasks"}])
    monkeypatch.setattr(notion, "source_schema", lambda sid: [{"name": "Status", "type": "status", "options": [sid]}])
    assert client.get("/api/providers/notion/sources").json() == [{"id": "ds1", "title": "Tasks"}]
    assert client.get("/api/providers/notion/sources/ds1").json()[0]["options"] == ["ds1"]


def test_notion_docs_needs_root_page_and_feeds_agents(client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        notion, "search_pages", lambda q: [{"id": "p1", "title": f"Docs {q}", "url": "https://notion.so/p1"}]
    )
    assert client.get("/api/providers/notion/pages?q=eng").json()[0]["title"] == "Docs eng"
    client.post("/api/providers/notion_docs/check")
    r = client.patch("/api/providers/notion_docs", json={"enabled": True})
    assert r.status_code == 409
    assert "root page" in r.json()["detail"]
    allow_workspace(client.app.state.database, tmp_path)
    run = {"title": "Fix", "prompt": "fix it", "project_dir": str(tmp_path), "cli": "claude"}
    client.post("/api/runs", json=run)
    config = {"root_page_id": "p1", "root_page_title": "Engineering", "root_page_url": "https://notion.so/p1"}
    on = client.patch("/api/providers/notion_docs", json={"config": config, "enabled": True}).json()
    assert on["active"]
    assert on["open_items"] == 0
    assert on["poll_seconds"] == 300
    client.post("/api/runs", json=run)
    with client.app.state.database.session() as db:
        from sqlalchemy import select

        from charles.modules.tasks.domain.model import Task

        prompts = [t.prompt for t in db.scalars(select(Task).order_by(Task.id))]
    assert prompts[0] == "fix it"
    assert prompts[1].endswith("Engineering https://notion.so/p1")


@pytest.mark.usefixtures("_restore_limiter")
def test_api_shows_limits_and_returns_429(client, monkeypatch):
    ratelimit.configure(RateLimiter({"gitlab": Limit(10, 3600), "notion": Limit(1, 60)}, bucket_of=catalog.bucket_of))
    cards = {p["kind"]: p for c in client.get("/api/providers").json() for p in c["providers"]}
    assert (cards["gitlab"]["rate_limit"], cards["gitlab"]["rate_env"]) == ("10/h", "CHARLES_RATE_LIMIT_GITLAB")
    assert cards["notion_docs"]["rate_env"] == "CHARLES_RATE_LIMIT_NOTION"

    def listing():
        ratelimit.check()
        return []

    monkeypatch.setattr(notion, "list_sources", listing)
    assert client.get("/api/providers/notion/sources").status_code == 200
    r = client.get("/api/providers/notion/sources")
    assert r.status_code == 429
    assert r.json()["code"] == "RATE_LIMITED"


def test_item_kinds(client):
    kinds = client.get("/api/providers/item-kinds").json()
    assert kinds[0] == {"key": "checks_failed", "label": "Checks failing", "session_label": "Fix pipeline"}
    assert {"github_mention", "gitlab_mention", "notion_task"} <= {k["key"] for k in kinds}
