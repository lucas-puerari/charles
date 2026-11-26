"""Inbox API: listing, triage (done, snooze, seen) and fast actions, through the HTTP interface."""

from datetime import timedelta
import os

import pytest
from sqlalchemy import event

from charles.core.clock import now
from charles.integrations import runner as cli
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.tasks.domain.model import Task
from tests.conftest import FAKE_ITEMS


def enable_gitlab(client):
    return client.patch("/api/providers/gitlab", json={"enabled": True})


def seed(client, database):
    """Two GitLab items in the inbox, and two sessions online."""
    client.post("/api/providers/gitlab/check")
    FAKE_ITEMS["gitlab"] = [
        {"kind": "checks_failed", "ref": "g/p!2", "title": "Fix CI", "url": "https://x/2", "project": "g/p"},
        {"kind": "review_requested", "ref": "g/p!3", "title": "Review", "url": "https://x/3", "project": "g/p"},
    ]
    assert enable_gitlab(client).status_code == 200
    FAKE_ITEMS.clear()
    with database.session() as db:
        db.add(
            AgentSession(
                cli="pi",
                external_id="w",
                origin="charles-run",
                status="waiting",
                online=True,
                pid=os.getpid(),
                turns=0,
                requests=0,
                tokens_in=0,
                tokens_out=0,
                cache_read=0,
                cache_write=0,
                cost=0,
            )
        )
        db.add(
            AgentSession(
                cli="pi",
                external_id="r",
                origin="charles-run",
                status="running",
                online=True,
                turns=0,
                requests=0,
                tokens_in=0,
                tokens_out=0,
                cache_read=0,
                cache_write=0,
                cost=0,
            )
        )
        # Started outside Charles: never in the inbox, even while it waits.
        db.add(AgentSession(cli="pi", external_id="outside", status="waiting", online=True))


def test_inbox_actions(client, database):
    seed(client, database)
    inbox = client.get("/api/inbox").json()
    assert {i["kind"] for i in inbox["items"]} == {"checks_failed", "review_requested"}
    assert sorted(a["external_id"] for a in inbox["sessions"]) == ["r", "w"]
    first, second = inbox["items"]
    assert client.post(f"/api/inbox/{first['id']}/snooze", json={"hours": 2}).json()["state"] == "snoozed"
    assert client.post(f"/api/inbox/{second['id']}/done").json()["state"] == "done"
    assert client.get("/api/inbox").json()["items"] == []
    with database.session() as db:
        db.get(AttentionItem, first["id"]).snooze_until = now() - timedelta(minutes=1)
    assert [i["id"] for i in client.get("/api/inbox").json()["items"]] == [first["id"]]
    assert client.post("/api/inbox/999/done").status_code == 404


def test_inbox_query_count_does_not_grow_with_items(client, database):
    def add_items(start, stop):
        latest_ids = {}
        with database.session() as db:
            for n in range(start, stop):
                item = AttentionItem(
                    source="notion_docs",
                    kind="notion_comment",
                    fingerprint=f"item-{n}",
                    title=f"Item {n}",
                    state="snoozed" if n % 2 else "open",
                    snooze_until=now() + timedelta(days=1) if n % 2 else None,
                    payload={},
                    first_seen_at=now(),
                    updated_at=now(),
                )
                db.add(item)
                db.flush()
                for title in ("old", "latest"):
                    run = Task(
                        title=title,
                        prompt="p",
                        project_dir="/w",
                        source_item_id=item.id,
                        created_at=now(),
                        updated_at=now(),
                    )
                    db.add(run)
                    db.flush()
                    latest_ids[item.id] = run.id
        return latest_ids

    def request_with_count():
        statements = []

        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        event.listen(database.engine, "before_cursor_execute", record)
        try:
            response = client.get("/api/inbox")
        finally:
            event.remove(database.engine, "before_cursor_execute", record)
        assert response.status_code == 200
        return response.json(), len(statements)

    latest_ids = add_items(0, 2)
    small, small_count = request_with_count()
    latest_ids.update(add_items(2, 10))
    large, large_count = request_with_count()
    assert large_count == small_count
    assert len(small["items"] + small["snoozed"]) == 2
    assert len(large["items"] + large["snoozed"]) == 10
    assert {item["id"]: item["run"]["id"] for item in large["items"] + large["snoozed"]} == latest_ids


class TestTriage:
    def seed(self, client, updated_at="2026-01-01T10:00:00Z"):
        client.post("/api/providers/gitlab/check")
        FAKE_ITEMS["gitlab"] = [
            {"kind": "review_requested", "ref": "g/p!3", "title": "Review", "payload": {"updated_at": updated_at}},
            {"kind": "checks_failed", "ref": "g/p!4", "title": "No source time"},
            {"kind": "checks_failed", "ref": "g/p!5", "title": "Bad time", "payload": {"updated_at": "yesterday"}},
        ]
        assert enable_gitlab(client).status_code == 200
        return {i["title"]: i for i in client.get("/api/inbox").json()["items"]}

    def test_unread_until_seen_and_again_after_a_source_change(self, client):
        items = self.seed(client)
        assert all(i["unread"] for i in items.values())
        ids = [i["id"] for i in items.values()]
        assert client.post("/api/inbox/seen", json={"ids": [*ids, 999]}).status_code == 204
        assert not any(i["unread"] for i in client.get("/api/inbox").json()["items"])
        # the source changes the review after you saw it
        FAKE_ITEMS["gitlab"][0]["payload"] = {"updated_at": "2999-01-01T00:00:00+00:00"}
        client.post("/api/providers/gitlab/sync")
        unread = {i["title"] for i in client.get("/api/inbox").json()["items"] if i["unread"]}
        assert unread == {"Review"}
        client.post("/api/inbox/seen", json={"ids": ids[1:], "seen": False})
        unread = {i["title"] for i in client.get("/api/inbox").json()["items"] if i["unread"]}
        assert unread == {"Review", "No source time", "Bad time"}
        assert client.post("/api/inbox/seen", json={"ids": []}).status_code == 422

    def test_snooze_until_a_time_then_bring_back(self, client):
        item = self.seed(client)["Review"]
        later = (now() + timedelta(days=2)).isoformat()
        snoozed = client.post(f"/api/inbox/{item['id']}/snooze", json={"until": later})
        assert snoozed.json()["state"] == "snoozed"
        inbox = client.get("/api/inbox").json()
        assert [i["id"] for i in inbox["snoozed"]] == [item["id"]]
        assert item["id"] not in {i["id"] for i in inbox["items"]}
        for bad in ((now() - timedelta(minutes=1)).isoformat(), (now() + timedelta(days=91)).isoformat()):
            assert client.post(f"/api/inbox/{item['id']}/snooze", json={"until": bad}).status_code == 400
        back = client.post(f"/api/inbox/{item['id']}/unsnooze")
        assert (back.json()["state"], back.json()["snooze_until"]) == ("open", None)
        assert client.post(f"/api/inbox/{item['id']}/unsnooze").json()["state"] == "open"  # no-op when not snoozed
        assert client.get("/api/inbox").json()["snoozed"] == []
        assert client.post("/api/inbox/999/unsnooze").status_code == 404


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def run(argv, **kw):
        seen.append((argv, kw.get("stdin")))
        return ""

    def run_json(argv, **kw):
        seen.append((argv, kw.get("stdin")))
        return {}

    monkeypatch.setattr(cli, "run", run)
    monkeypatch.setattr(cli, "run_json", run_json)
    return seen


def test_endpoint(client, calls):
    client.post("/api/providers/gitlab/check")
    FAKE_ITEMS["gitlab"] = [{"kind": "review_requested", "ref": "grp/app!3", "title": "Review me", "url": "https://x"}]
    client.patch("/api/providers/gitlab", json={"enabled": True})
    (listed,) = client.get("/api/inbox").json()["items"]
    assert listed["actions"] == ["approve"]
    FAKE_ITEMS["gitlab"] = []  # approved: the provider stops reporting it
    out = client.post(f"/api/inbox/{listed['id']}/actions/approve", json={})
    assert out.status_code == 200
    assert out.json()["state"] == "open"  # the answer does not wait for the refresh
    # The refresh ran after the answer: the provider no longer reports it, so it is done.
    assert client.get("/api/inbox").json()["items"] == []
    assert calls[0][0][3] == "gitlab.example"  # the detected host is used
    bad = client.post(f"/api/inbox/{listed['id']}/actions/merge", json={})
    assert bad.status_code == 400


def test_endpoint_rebase_keeps_the_item_open(client, calls):
    client.post("/api/providers/gitlab/check")
    behind = {"bot": True, "ci": "success", "merge_status": "need_rebase", "conflicts": False}
    FAKE_ITEMS["gitlab"] = [
        {"kind": "review_requested", "ref": "grp/app!4", "title": "Bump", "url": "https://x", "payload": behind}
    ]
    client.patch("/api/providers/gitlab", json={"enabled": True})
    (listed,) = client.get("/api/inbox").json()["items"]
    assert listed["actions"] == ["approve", "rebase"]
    out = client.post(f"/api/inbox/{listed['id']}/actions/rebase", json={})
    assert out.status_code == 200
    assert out.json()["state"] == "open"  # still reported by GitLab: it stays in the inbox
    FAKE_ITEMS["gitlab"] = []


def test_endpoint_without_provider(client, database, calls):
    with database.session() as db:
        row = AttentionItem(
            source="notion_docs",
            kind="notion_comment",
            fingerprint="manual",
            title="t",
            state="open",
            payload={"ref": "d1"},
            first_seen_at=now(),
            updated_at=now(),
        )
        db.add(row)
        db.flush()
        item_id = row.id
    assert client.post(f"/api/inbox/{item_id}/actions/reply", json={"text": "on it"}).status_code == 200
