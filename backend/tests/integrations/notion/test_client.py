"""Notion through ntn: tasks, pickers, documentation comments."""

import json

import pytest

from charles.integrations import runner as cli
from charles.integrations.base import ProviderError
from charles.integrations.notion import client as notion
from charles.integrations.notion.client import Notion
from charles.integrations.notion.client import page_status
from charles.integrations.notion.client import page_title
from charles.integrations.notion.client import task_details


def page(pid, title, status):
    return {
        "id": pid,
        "url": f"https://notion.so/{pid}",
        "last_edited_time": "2026-11-17T10:00:00Z",
        "properties": {
            "Name": {"type": "title", "title": [{"plain_text": title}]},
            "Status": {"type": "status", "status": {"name": status}},
        },
    }


class TestNotion:
    def test_query_paginates_with_filter(self, monkeypatch):
        bodies = []

        def fake(argv, stdin=None):
            if argv[2] == "/v1/comments":
                return {"results": [], "has_more": False}
            assert argv[:3] == ["ntn", "api", "/v1/data_sources/ds1/query"]
            body = json.loads(stdin)
            bodies.append(body)
            if "start_cursor" not in body:
                return {"results": [page("a", "Write spec", "Doing")], "has_more": True, "next_cursor": "c2"}
            return {"results": [page("b", "Fix bug", "To do")], "has_more": False}

        monkeypatch.setattr(cli, "run_json", fake)
        n = Notion({"source_id": "ds1", "statuses": ["Doing", "To do"], "assignee_property": "Owner", "user_id": "u1"})
        found = n.fetch()
        assert [f.title for f in found] == ["Write spec", "Fix bug"]
        assert found[0].payload["status"] == "Doing"
        assert bodies[0]["filter"]["and"][1] == {"property": "Owner", "people": {"contains": "u1"}}
        plain = Notion({"source_id": "ds1", "statuses": ["Doing"]})._filter()
        assert plain == {"or": [{"property": "Status", "status": {"equals": "Doing"}}]}

    def test_stops_after_max_pages_and_needs_config(self, monkeypatch):
        monkeypatch.setattr(notion, "MAX_PAGES", 2)
        calls = []
        monkeypatch.setattr(
            cli,
            "run_json",
            lambda _argv, **_k: calls.append(1) or {"results": [], "has_more": True, "next_cursor": "c"},
        )
        assert Notion({"source_id": "x", "statuses": ["a"]}).fetch() == []
        assert notion.list_sources() == []
        assert notion.list_comments("p") == []
        assert len(calls) == 6
        with pytest.raises(ProviderError, match="Choose"):
            Notion({}).fetch()

    def test_whoami_sources_schema(self, monkeypatch):
        me = {"bot": {"owner": {"user": {"name": "Lucas", "id": "u1"}}, "workspace_name": "Intella"}}
        search = {
            "results": [{"id": "b", "title": [{"plain_text": "Tasks"}]}, {"id": "a", "title": []}],
            "has_more": False,
        }
        schema = {
            "properties": {
                "Status": {"type": "status", "status": {"options": [{"name": "To do"}, {"name": "Done"}]}},
                "Owner": {"type": "people"},
                "Due": {"type": "date"},
            }
        }

        def fake(argv, stdin=None):
            return {"/v1/users/me": me, "/v1/search": search, "/v1/data_sources/b": schema}[argv[2]]

        monkeypatch.setattr(cli, "run_json", fake)
        assert notion.whoami() == {"name": "Lucas", "user_id": "u1", "workspace": "Intella"}
        assert Notion({}).whoami() == "Lucas"
        assert notion.list_sources() == [{"id": "b", "title": "Tasks"}, {"id": "a", "title": "Untitled"}]
        assert notion.source_schema("b") == [
            {"name": "Status", "type": "status", "options": ["To do", "Done"]},
            {"name": "Owner", "type": "people", "options": []},
        ]
        monkeypatch.setattr(cli, "run_json", lambda _argv, **_k: {"name": "bot"})
        assert notion.whoami() == {"name": "bot", "user_id": "", "workspace": ""}

    def test_search_pages_and_docs_provider(self, monkeypatch):
        seen = []

        def fake(argv, stdin=None):
            seen.append(json.loads(stdin))
            return {
                "results": [
                    {
                        "id": "p1",
                        "url": "https://n/p1",
                        "properties": {"t": {"type": "title", "title": [{"plain_text": "Eng"}]}},
                    }
                ]
            }

        monkeypatch.setattr(cli, "run_json", fake)
        assert notion.search_pages("eng") == [{"id": "p1", "title": "Eng", "url": "https://n/p1"}]
        assert seen[0]["filter"] == {"property": "object", "value": "page"}
        with pytest.raises(ProviderError, match="root page"):
            notion.NotionDocs({}).fetch()
        monkeypatch.setattr(notion, "whoami", lambda: {"name": "Lucas", "user_id": "u", "workspace": "I"})
        assert notion.NotionDocs({}).whoami() == "Lucas"


def comment(cid, discussion, author, text="hi", mention=None, at="2026-11-17T10:00:00Z"):
    rich = [{"type": "text", "plain_text": text}]
    if mention:
        rich.append({"type": "mention", "plain_text": "@x", "mention": {"type": "user", "user": {"id": mention}}})
    return {
        "id": cid,
        "discussion_id": discussion,
        "created_by": {"id": author},
        "display_name": f"name-{author}",
        "created_time": at,
        "rich_text": rich,
    }


THREADS = [
    comment("1", "d-mine-answered", "ana"),
    comment("2", "d-mine-answered", "me"),  # I answered last: nothing to do
    comment("3", "d-asked", "me"),
    comment("4", "d-asked", "ana", "what about X?"),  # reply in a thread I took part in
    comment("5", "d-mention", "bob", "can you check", mention="me"),
    comment("6", "d-other", "bob", "note for ana"),  # neither mine nor mentioning me
]


class TestNotionComments:
    def test_the_thread_keeps_every_comment_in_full(self, monkeypatch):
        long = "x" * 500
        monkeypatch.setattr(notion, "list_comments", lambda _pid: [comment("1", "d", "ana", long)])
        (found,) = notion.comments_for_me("p", "Spec", None, "me", owner=True)
        assert found.title == f"Spec: {'x' * 140}"  # the row shows the start
        assert found.payload["thread"][0]["text"] == long  # the thread keeps it all

    def test_rule(self, monkeypatch):
        monkeypatch.setattr(notion, "list_comments", lambda _pid: THREADS)
        refs = {f.ref for f in notion.comments_for_me("p", "Spec", "https://n/p", "me", owner=False)}
        assert refs == {"d-asked", "d-mention"}
        owned = notion.comments_for_me("p", "Spec", "https://n/p", "me", owner=True)
        assert {f.ref for f in owned} == {"d-asked", "d-mention", "d-other"}
        asked = next(f for f in owned if f.ref == "d-asked")
        assert asked.kind == "notion_comment"
        assert asked.title == "Spec: what about X?"
        assert asked.payload == {
            "page": "Spec",
            "author": "name-ana",
            "updated_at": "2026-11-17T10:00:00Z",
            "comments": 2,
            "why": "replied",
            "thread": [
                {"author": "name-me", "at": "2026-11-17T10:00:00Z", "text": "hi"},
                {"author": "name-ana", "at": "2026-11-17T10:00:00Z", "text": "what about X?"},
            ],
        }
        assert {f.ref: f.payload["why"] for f in owned} == {
            "d-asked": "replied",
            "d-mention": "mentioned",
            "d-other": "your_task",
        }
        assert notion.comments_for_me("p", "Spec", None, "", owner=True) == []

    def test_empty_comment_text_and_pagination(self, monkeypatch):
        pages = [
            {"results": [comment("1", "d", "ana", text="")], "has_more": True, "next_cursor": "c"},
            {"results": [], "has_more": False},
        ]
        argvs = []
        monkeypatch.setattr(cli, "run_json", lambda argv, **_k: argvs.append(argv) or pages.pop(0))
        (found,) = notion.comments_for_me("p", "Spec", None, "me", owner=True)
        assert found.title == "Spec"
        assert found.payload["thread"] == [{"author": "name-ana", "at": "2026-11-17T10:00:00Z", "text": ""}]
        assert argvs[0][5] == "block_id==p"
        assert argvs[1][-1] == "start_cursor==c"

    def test_tasks_include_comment_threads(self, monkeypatch):
        def fake(argv, stdin=None):
            if argv[2] == "/v1/comments":
                return {"results": [comment("1", "d1", "ana", "status?")], "has_more": False}
            return {"results": [page("a", "Write spec", "Doing")], "has_more": False}

        monkeypatch.setattr(cli, "run_json", fake)
        found = Notion(
            {"source_id": "ds", "statuses": ["Doing"], "assignee_property": "Owner", "user_id": "me"}
        ).fetch()
        assert [(f.kind, f.ref) for f in found] == [("notion_task", "a"), ("notion_comment", "d1")]

    def test_docs_walks_sub_pages(self, monkeypatch):
        children = {
            "/v1/blocks/root/children": [
                {
                    "results": [{"type": "child_page", "id": "c1", "child_page": {"title": "API"}}],
                    "has_more": True,
                    "next_cursor": "n",
                },
                {
                    "results": [{"type": "paragraph", "id": "x"}, {"type": "child_page", "id": "c2", "child_page": {}}],
                    "has_more": False,
                },
            ],
            "/v1/blocks/c1/children": [{"results": [], "has_more": False}],
            "/v1/blocks/c2/children": [{"results": [], "has_more": False}],
        }

        def fake(argv, **_k):
            if argv[2] == "/v1/comments":
                pid = argv[5].split("==")[1]
                hits = [comment("1", f"d-{pid}", "ana", mention="me")] if pid == "c1" else []
                return {"results": hits, "has_more": False}
            return children[argv[2]].pop(0)

        monkeypatch.setattr(cli, "run_json", fake)
        docs = notion.NotionDocs({"root_page_id": "root", "root_page_url": "https://n/root", "user_id": "me"})
        found = docs.fetch()
        assert [(f.ref, f.url) for f in found] == [("d-c1", "https://www.notion.so/c1")]
        assert found[0].title.startswith("API: ")

    def test_docs_children_pagination_cap(self, monkeypatch):
        monkeypatch.setattr(notion, "MAX_PAGES", 1)
        monkeypatch.setattr(cli, "run_json", lambda _argv, **_k: {"results": [], "has_more": True, "next_cursor": "c"})
        assert notion.NotionDocs({"root_page_id": "r"}).pages() == [("r", "Documentation")]

    def test_docs_page_cap(self, monkeypatch):
        monkeypatch.setattr(notion, "MAX_DOC_PAGES", 2)
        monkeypatch.setattr(
            cli,
            "run_json",
            lambda argv, **_k: {
                "results": [{"type": "child_page", "id": f"{argv[2]}x", "child_page": {"title": "t"}}],
                "has_more": False,
            },
        )
        assert len(notion.NotionDocs({"root_page_id": "r"}).pages()) == 2

    def test_page_helpers(self):
        assert (
            page_title(
                {"properties": {"S": {"type": "status"}, "N": {"type": "title", "title": [{"plain_text": "Hi"}]}}}
            )
            == "Hi"
        )
        assert page_title({"properties": {}}) == "Untitled"
        assert page_title({"properties": {"N": {"type": "title", "title": []}}}) == "Untitled"
        assert page_status({"properties": {"S": {"type": "select", "select": {"name": "Doing"}}}}, "S") == "Doing"
        assert page_status({"properties": {"S": {"type": "select", "select": None}}}, "S") is None

    def test_task_details(self):
        props = {
            "Id": {"type": "unique_id", "unique_id": {"number": 7, "prefix": "MR"}},
            "Other id": {"type": "unique_id", "unique_id": {"number": 9, "prefix": None}},
            "Priority": {"type": "select", "select": {"name": "High"}},
            "Epic": {"type": "select", "select": None},
            "Area": {"type": "select", "select": {"name": "UI"}},
            "Due": {"type": "date", "date": {"start": "2026-12-01", "end": None}},
            "Created": {"type": "date", "date": {"start": "2026-01-01"}},
            "Estimation (h)": {"type": "formula", "formula": {"type": "number", "number": 2.25}},
            "Blocked by statuses": {
                "type": "rollup",
                "rollup": {
                    "array": [
                        {"type": "status", "status": {"name": "Done"}},
                        {"type": "status", "status": {"name": "Not started"}},
                    ]
                },
            },
            "Sprint status": {
                "type": "rollup",
                "rollup": {"array": [{"type": "status", "status": {"name": "Active"}}]},
            },
        }
        assert task_details({"properties": props}) == {
            "task_id": "MR-7",
            "priority": "High",
            "due": "2026-12-01",
            "estimate_h": 2.2,
            "blocked": True,
            "sprint_active": True,
        }
        bare = {
            "Id": {"type": "unique_id", "unique_id": {"number": 3, "prefix": None}},
            "Due": {"type": "date", "date": None},
        }
        assert task_details({"properties": bare}) == {"task_id": "3"}
        done = {
            "Estimate": {"type": "number", "number": 0},
            "Blocked by": {
                "type": "rollup",
                "rollup": {"array": [{"type": "status", "status": {"name": "Done"}}, {"type": "x"}]},
            },
            "Sprint": {"type": "rollup", "rollup": {}},
        }
        assert task_details({"properties": done}) == {"blocked": False, "sprint_active": False}
        assert task_details({}) == {}
        assert task_details({"properties": {"Id": {"type": "unique_id", "unique_id": {"number": None}}}}) == {}
