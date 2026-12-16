"""Notion's adapters: the task database and the documentation, both through the ``ntn`` login."""

from collections.abc import Mapping
from typing import Any

from charles.core.exceptions import DomainValidationError
from charles.integrations.adapter import Adapter
from charles.integrations.adapter import ItemRef
from charles.integrations.adapter import Presentation
from charles.integrations.base import Integration
from charles.integrations.notion import actions
from charles.integrations.notion import client

REPLY_MAX = 2000


class _Notion(Adapter):
    """What both Notion providers share: the ``ntn`` login and replies in comment threads."""

    cli = "ntn"

    def identify(self, config: dict[str, Any]) -> dict[str, Any]:  # ruff: ignore[unused-method-parameter]
        """The owner and workspace of the ``ntn`` login (shared by both Notion providers)."""
        me = client.whoami()
        account = f"{me['name']} · {me['workspace']}" if me["workspace"] else me["name"]
        return {"account": account, "user_id": me["user_id"]}

    def actions(self, kind: str, payload: Mapping[str, Any]) -> list[str]:  # ruff: ignore[unused-method-parameter]
        """Reply to a comment thread."""
        return ["reply"] if kind == "notion_comment" else []

    def perform(
        self, item: ItemRef, action: str, config: dict[str, Any], *, status: str | None, text: str | None
    ) -> None:
        """Reply in the item's comment thread (``text``, required)."""
        if action != "reply":
            super().perform(item, action, config, status=status, text=text)
        reply = (text or "").strip()
        if not reply:
            raise DomainValidationError("Write the reply first")
        actions.reply(item.ref, reply[:REPLY_MAX])


class NotionTasksAdapter(_Notion):
    """Tasks assigned to you in a Notion database, and the comments on them."""

    def client(self, config: dict[str, Any]) -> Integration:
        """Polls the task database."""
        return client.Notion(config)

    def actions(self, kind: str, payload: Mapping[str, Any]) -> list[str]:
        """Change a task's status; reply to a comment."""
        return ["set_status"] if kind == "notion_task" else super().actions(kind, payload)

    def perform(
        self, item: ItemRef, action: str, config: dict[str, Any], *, status: str | None, text: str | None
    ) -> None:
        """Move a task to ``status`` (one of the database's), or reply to a comment."""
        if action != "set_status":
            super().perform(item, action, config, status=status, text=text)
            return
        new_status = (status or "").strip()
        if not new_status:
            raise DomainValidationError("Choose the new status")
        prop, prop_type = str(config.get("status_property") or "Status"), str(config.get("status_type") or "status")
        actions.set_status(item.ref, new_status, prop=prop, prop_type=prop_type)

    def statuses(self, config: dict[str, Any]) -> list[str]:
        """The options of the database's status property."""
        source_id = config.get("source_id")
        if not source_id:
            return []
        prop = str(config.get("status_property") or "Status")
        schema = client.source_schema(str(source_id))
        return next((list(p["options"]) for p in schema if p["name"] == prop), [])

    def present(self, kind: str, ref: str, payload: Mapping[str, Any]) -> Presentation:  # ruff: ignore[unused-method-parameter]
        """A task by its ID ("MRCV2-3"), when the database has one."""
        task_id = payload.get("task_id")
        return Presentation(short_ref=task_id if kind == "notion_task" and isinstance(task_id, str) else None)


class NotionDocsAdapter(_Notion):
    """Comments in the documentation that wait for you."""

    def client(self, config: dict[str, Any]) -> Integration:
        """Polls the documentation pages."""
        return client.NotionDocs(config)
