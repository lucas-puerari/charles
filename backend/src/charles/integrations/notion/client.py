"""Notion through ``ntn``: pages of a task data source in the statuses you choose."""

import json
from typing import Any

from charles.integrations import runner
from charles.integrations.base import Found
from charles.integrations.base import ProviderError

MAX_PAGES = 5
MAX_DOC_PAGES = 150


def _plain(rich: list[dict[str, Any]] | None) -> str:
    return "".join(part.get("plain_text", "") for part in rich or [])


def page_title(page: dict[str, Any]) -> str:
    """Text of the page's title property."""
    for prop in (page.get("properties") or {}).values():
        if prop.get("type") == "title":
            return _plain(prop.get("title")) or "Untitled"
    return "Untitled"


def page_status(page: dict[str, Any], prop_name: str) -> str | None:
    """Value of a status or select property."""
    prop = (page.get("properties") or {}).get(prop_name) or {}
    value = prop.get(prop.get("type") or "") or {}
    name = value.get("name") if isinstance(value, dict) else None
    return str(name) if name else None


_CLOSED = {"done", "complete", "completed", "archived", "canceled", "cancelled"}
_ACTIVE_SPRINT = {"active", "current", "in progress"}


def _rollup_statuses(prop: dict[str, Any]) -> list[str]:
    """Status or select names in a rollup that shows them (e.g. the statuses of the blocking tasks)."""
    out = []
    for value in (prop.get("rollup") or {}).get("array") or []:
        inner = value.get(value.get("type") or "")
        if isinstance(inner, dict) and inner.get("name"):
            out.append(str(inner["name"]))
    return out


def task_details(page: dict[str, Any]) -> dict[str, Any]:
    """What a task row shows besides its status, when its database has it.

    Found by type and name, so any task database works: the first ``unique_id`` property is the ID, select
    properties named Priority and Epic, the first date property with "due" in its name, a number or formula
    starting with "estimat" (hours), a relation with "blocked by" in its name (``blocked_by_ids``: the pages it
    depends on, which :meth:`Notion.fetch` reads), and a rollup with "sprint" in its name (in the active sprint).
    """
    details: dict[str, Any] = {}
    for name, prop in (page.get("properties") or {}).items():
        kind, lower = prop.get("type"), name.lower()
        value = prop.get(kind or "")
        if kind == "unique_id" and isinstance(value, dict) and "task_id" not in details:
            number, prefix = value.get("number"), value.get("prefix")
            if number is not None:
                details["task_id"] = f"{prefix}-{number}" if prefix else str(number)
        elif kind == "select" and lower in {"priority", "epic"}:
            label = page_status(page, name)
            if label:
                details[lower] = label
        elif kind == "date" and "due" in lower and isinstance(value, dict) and value.get("start"):
            details.setdefault("due", str(value["start"]))
        elif kind in {"number", "formula"} and lower.startswith("estimat"):
            hours = value.get("number") if kind == "formula" and isinstance(value, dict) else value
            if isinstance(hours, int | float) and hours > 0:
                details.setdefault("estimate_h", round(float(hours), 1))
        elif kind == "relation" and "blocked by" in lower and isinstance(value, list):
            ids = [str(r["id"]) for r in value if isinstance(r, dict) and r.get("id")]
            if ids:
                details["blocked_by_ids"] = ids
        elif kind == "rollup" and "sprint" in lower:
            details["sprint_active"] = any(s.lower() in _ACTIVE_SPRINT for s in _rollup_statuses(prop))
    return details


def _api(path: str, body: dict[str, Any] | None = None) -> Any:  # ruff: ignore[any-type]
    argv = ["ntn", "api", path]
    if body is None:
        return runner.run_json(argv)
    return runner.run_json([*argv, "-X", "POST", "-d", "@-"], stdin=json.dumps(body))


def whoami() -> dict[str, str]:
    """Owner and workspace of the ``ntn`` login."""
    me = _api("/v1/users/me")
    bot = me.get("bot") or {}
    owner = ((bot.get("owner") or {}).get("user") or {}).get("name") or me.get("name") or "Notion"
    return {
        "name": str(owner),
        "user_id": str(((bot.get("owner") or {}).get("user") or {}).get("id") or ""),
        "workspace": str(bot.get("workspace_name") or ""),
    }


def list_sources() -> list[dict[str, str]]:
    """Task databases (data sources) the login can read."""
    out: list[dict[str, str]] = []
    cursor: str | None = None
    for _ in range(MAX_PAGES):
        body: dict[str, Any] = {"filter": {"property": "object", "value": "data_source"}, "page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        data = _api("/v1/search", body)
        out.extend(
            {"id": str(r["id"]), "title": _plain(r.get("title")) or "Untitled"} for r in data.get("results") or []
        )
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return sorted(out, key=lambda s: s["title"].lower())


def search_pages(query: str) -> list[dict[str, str]]:
    """Pages matching ``query`` (to pick the root page of the documentation)."""
    body = {"query": query, "filter": {"property": "object", "value": "page"}, "page_size": 20}
    data = _api("/v1/search", body)
    return [
        {"id": str(p["id"]), "title": page_title(p), "url": str(p.get("url") or "")} for p in data.get("results") or []
    ]


def source_schema(source_id: str) -> list[dict[str, Any]]:
    """Status/select properties (with their options) and people properties of a data source."""
    data = _api(f"/v1/data_sources/{source_id}")
    props = []
    for name, prop in (data.get("properties") or {}).items():
        kind = prop.get("type")
        if kind in {"status", "select"}:
            options = [o["name"] for o in (prop.get(kind) or {}).get("options") or []]
            props.append({"name": name, "type": kind, "options": options})
        elif kind == "people":
            props.append({"name": name, "type": kind, "options": []})
    return props


# A dependency whose page the login cannot read: still counted as blocking, since its state is unknown.
UNREADABLE = "A task Charles cannot read"


def dependency(page_id: str, status_property: str) -> dict[str, Any]:
    """A task another depends on: its ID, title, link, and whether it is closed (``done``)."""
    try:
        page = _api(f"/v1/pages/{page_id}")
    except ProviderError:
        return {"task_id": None, "title": UNREADABLE, "url": None, "done": False}
    status = page_status(page, status_property) or ""
    return {
        "task_id": task_details(page).get("task_id"),
        "title": page_title(page),
        "url": page.get("url"),
        "done": status.lower() in _CLOSED,
    }


def user_name(user_id: str) -> str | None:
    """A Notion user's name, or None when the login cannot read it (a guest, a removed member, no user access)."""
    try:
        name = _api(f"/v1/users/{user_id}").get("name")
    except ProviderError:
        return None
    return str(name) if name else None


class Notion:
    """Notion via the ``ntn`` CLI and its existing login."""

    def __init__(self, config: dict[str, Any]) -> None:
        """``config``: source_id, status_property, status_type, statuses, assignee_property, user_id."""
        self.source_id = str(config.get("source_id") or "").strip()
        self.status_property = str(config.get("status_property") or "Status")
        self.status_type = str(config.get("status_type") or "status")
        self.statuses = [str(s) for s in config.get("statuses") or []]
        self.assignee_property = str(config.get("assignee_property") or "")
        self.user_id = str(config.get("user_id") or "")

    def whoami(self) -> str:
        """Owner name of the login."""
        return whoami()["name"]

    def _dependency(self, page_id: str, seen: dict[str, dict[str, Any]]) -> dict[str, Any]:
        if page_id not in seen:
            seen[page_id] = dependency(page_id, self.status_property)
        return seen[page_id]

    def _creator(self, page: dict[str, Any], seen: dict[str, str | None]) -> dict[str, str]:
        """``{"created_by": name}`` for who created the page, each person read once per sync; empty when unknown."""
        user_id = str((page.get("created_by") or {}).get("id") or "")
        if not user_id:
            return {}
        if user_id not in seen:
            seen[user_id] = user_name(user_id)
        name = seen[user_id]
        return {"created_by": name} if name else {}

    def _filter(self) -> dict[str, Any]:
        by_status = {"or": [{"property": self.status_property, self.status_type: {"equals": s}} for s in self.statuses]}
        if self.assignee_property and self.user_id:
            mine = {"property": self.assignee_property, "people": {"contains": self.user_id}}
            return {"and": [by_status, mine]}
        return by_status

    def fetch(self) -> list[Found]:
        """Tasks assigned to you in the chosen statuses, plus open comment threads on them waiting for you."""
        if not self.source_id or not self.statuses:
            raise ProviderError("Choose the task database and the statuses to follow")
        found: list[Found] = []
        deps: dict[str, dict[str, Any]] = {}  # each dependency read once per sync, however many tasks share it
        people: dict[str, str | None] = {}  # each creator's name read once per sync
        cursor: str | None = None
        for _ in range(MAX_PAGES):
            body: dict[str, Any] = {"filter": self._filter(), "page_size": 100}
            if cursor:
                body["start_cursor"] = cursor
            data = _api(f"/v1/data_sources/{self.source_id}/query", body)
            for page in data.get("results") or []:
                title = page_title(page)
                details = task_details(page)
                blocking = [self._dependency(i, deps) for i in details.pop("blocked_by_ids", [])]
                found.append(
                    Found(
                        "notion_task",
                        str(page["id"]),
                        title,
                        page.get("url"),
                        None,
                        {
                            "status": page_status(page, self.status_property),
                            "updated_at": page.get("last_edited_time"),
                            **details,
                            **self._creator(page, people),
                            # The tasks it still waits for; closed ones no longer hold it back.
                            "depends_on": [d for d in blocking if not d["done"]],
                        },
                    )
                )
                found.extend(comments_for_me(str(page["id"]), title, page.get("url"), self.user_id, owner=True))
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return found


def list_comments(block_id: str) -> list[dict[str, Any]]:
    """Unresolved comments of a page or block (oldest first)."""
    out: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(MAX_PAGES):
        argv = ["ntn", "api", "/v1/comments", "-X", "GET", f"block_id=={block_id}", "page_size==100"]
        if cursor:
            argv.append(f"start_cursor=={cursor}")
        data = runner.run_json(argv)
        out.extend(data.get("results") or [])
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return out


def _mentions(comment: dict[str, Any], user_id: str) -> bool:
    return any(
        rt.get("type") == "mention" and ((rt.get("mention") or {}).get("user") or {}).get("id") == user_id
        for rt in comment.get("rich_text") or []
    )


def _comment_author(comment: dict[str, Any], people: dict[str, str | None]) -> str | None:
    """Who wrote the comment: its custom display name, else its creator's name (read once per sync); None when unknown.

    Notion lists a comment's creator by id only, so a person's name takes a ``/v1/users`` read.
    """
    shown = comment.get("display_name")
    if isinstance(shown, dict):
        shown = shown.get("resolved_name")
    if isinstance(shown, str) and shown:
        return shown
    author_id = str((comment.get("created_by") or {}).get("id") or "")
    if not author_id:
        return None
    if author_id not in people:
        people[author_id] = user_name(author_id)
    return people[author_id]


def comments_for_me(page_id: str, page_title_: str, url: str | None, user_id: str, *, owner: bool) -> list[Found]:
    """Open discussions on a page that wait for ``user_id``.

    A discussion waits for you when its last comment is not yours and either you own the
    page (``owner``: a task assigned to you), you are mentioned in it, or you took part in it.
    Its payload keeps the whole ``thread`` (author, time, full text of each comment).
    Each author's name is read once, and only for the discussions that wait for you.
    """
    if not user_id:
        return []
    people: dict[str, str | None] = {}
    threads: dict[str, list[dict[str, Any]]] = {}
    for comment in list_comments(page_id):
        threads.setdefault(str(comment.get("discussion_id")), []).append(comment)
    found = []
    for discussion_id, comments in threads.items():
        last = comments[-1]
        authors = {(c.get("created_by") or {}).get("id") for c in comments}
        if (last.get("created_by") or {}).get("id") == user_id:
            continue  # you answered last
        if not (owner or user_id in authors or any(_mentions(c, user_id) for c in comments)):
            continue
        thread = [
            {
                "author": _comment_author(c, people),
                "at": c.get("created_time"),
                "text": _plain(c.get("rich_text")).strip(),
            }
            for c in comments
        ]
        text = thread[-1]["text"]
        # Why it waits for you, most direct reason first.
        if any(_mentions(c, user_id) for c in comments):
            why = "mentioned"
        elif user_id in authors:
            why = "replied"
        else:
            why = "your_task"
        found.append(
            Found(
                "notion_comment",
                discussion_id,
                f"{page_title_}: {text[:140]}" if text else page_title_,
                url,
                None,
                {
                    "page": page_title_,
                    "author": thread[-1]["author"],
                    "updated_at": last.get("created_time"),
                    "comments": len(comments),
                    "why": why,
                    # Every comment in full, oldest first: the title keeps only the start of the last one.
                    "thread": thread,
                },
            )
        )
    return found


class NotionDocs:
    """Notion documentation: the root page is context for agents; open comment threads for you go to the inbox."""

    def __init__(self, config: dict[str, Any]) -> None:
        """``config``: root_page_id and root_page_url (entry point), user_id."""
        self.root_page_id = str(config.get("root_page_id") or "")
        self.root_page_url = str(config.get("root_page_url") or "")
        self.user_id = str(config.get("user_id") or "")

    def whoami(self) -> str:
        """Owner name of the login."""
        return whoami()["name"]

    def pages(self) -> list[tuple[str, str]]:
        """The root page and its sub-pages, breadth first, at most ``MAX_DOC_PAGES``."""
        queue: list[tuple[str, str]] = [(self.root_page_id, "Documentation")]
        seen: list[tuple[str, str]] = []
        while queue and len(seen) < MAX_DOC_PAGES:
            page_id, title = queue.pop(0)
            seen.append((page_id, title))
            cursor: str | None = None
            for _ in range(MAX_PAGES):
                argv = ["ntn", "api", f"/v1/blocks/{page_id}/children", "page_size==100"]
                if cursor:
                    argv.append(f"start_cursor=={cursor}")
                data = runner.run_json(argv)
                for block in data.get("results") or []:
                    if block.get("type") == "child_page":
                        queue.append(
                            (str(block["id"]), str((block.get("child_page") or {}).get("title") or "Untitled"))
                        )
                if not data.get("has_more"):
                    break
                cursor = data.get("next_cursor")
        return seen

    def fetch(self) -> list[Found]:
        """Open discussions in the documentation where you are mentioned or took part, waiting for you."""
        if not self.root_page_id:
            raise ProviderError("Choose the root page of the documentation")
        found: list[Found] = []
        for page_id, title in self.pages():
            url = f"https://www.notion.so/{page_id.replace('-', '')}"
            found.extend(comments_for_me(page_id, title, url, self.user_id, owner=False))
        return found
