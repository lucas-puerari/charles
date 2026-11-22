"""Inbox item fast actions: the item asks its provider's rules (the adapter registry) about its state."""

from datetime import UTC
from datetime import datetime

from charles.integrations.registry import ITEM_RULES
from charles.modules.inbox.domain.model import AttentionItem

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)


def make(**fields):
    """An item with the columns a test does not care about filled in."""
    return AttentionItem(**{"fingerprint": "f", "title": "t", "first_seen_at": AT, "updated_at": AT} | fields)


def item(source, kind, ref, **payload):
    return make(source=source, kind=kind, payload={"ref": ref, **payload})


class Rules:
    def __init__(self):
        self.asked = []

    def actions(self, source, kind, payload):
        self.asked.append((source, kind, dict(payload)))
        return ["poke"]


def test_the_item_asks_its_rules():
    rules = Rules()
    assert item("jira", "ticket", "J-1").actions(rules) == ["poke"]
    assert rules.asked == [("jira", "ticket", {"ref": "J-1"})]


def test_available_per_provider():
    assert item("gitlab", "review_requested", "g/p!1").actions(ITEM_RULES) == ["approve"]
    assert item("gitlab", "ready_to_merge", "g/p!1").actions(ITEM_RULES) == ["merge"]
    assert item("github", "ready_to_merge", "o/r#1").actions(ITEM_RULES) == ["merge"]
    assert item("gitlab", "checks_failed", "g/p!1").actions(ITEM_RULES) == []
    assert item("github", "checks_failed", "o/r#1", ci="failed", head_sha="abc").actions(ITEM_RULES) == [
        "retry_pipeline"
    ]
    assert item("notion_tasks", "notion_task", "p").actions(ITEM_RULES) == ["set_status"]
    assert item("notion_tasks", "notion_comment", "d").actions(ITEM_RULES) == ["reply"]
    assert item("notion_docs", "notion_comment", "d").actions(ITEM_RULES) == ["reply"]
    assert item("notion_docs", "notion_task", "d").actions(ITEM_RULES) == []
    assert item("jira", "other", "x").actions(ITEM_RULES) == []  # no adapter: nothing to offer
