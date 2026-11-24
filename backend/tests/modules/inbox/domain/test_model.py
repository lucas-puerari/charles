"""AttentionItem aggregate: reported, refreshed, closed, dismissed, snoozed, seen."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from charles.core.exceptions import DomainValidationError
from charles.integrations.registry import ITEM_RULES
from charles.modules.inbox.domain.events import ItemClosed
from charles.modules.inbox.domain.events import ItemOpened
from charles.modules.inbox.domain.model import DISMISSAL_GRACE
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.inbox.domain.model import Reported
from charles.modules.inbox.domain.model import fingerprint
from charles.modules.inbox.domain.model import snooze_until

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
LATER = AT + timedelta(hours=1)


def reported(**fields):
    return Reported(**{"kind": "checks_failed", "ref": "g/p!2", "title": "Fix CI"} | fields)


def test_fingerprint_is_bounded():
    assert fingerprint(1, "k", "r") == "1:k:r"
    assert len(fingerprint(1, "k", "r" * 400)) == 300


def test_report_opens_a_new_item():
    item = AttentionItem.report(
        provider_id=7,
        source="gitlab",
        reported=reported(title="t" * 600, url="u", project="g/p", payload={"ci": "failed"}),
        at=AT,
    )
    assert (item.id, item.provider_id, item.source, item.kind, item.fingerprint) == (
        None,
        7,
        "gitlab",
        "checks_failed",
        "7:checks_failed:g/p!2",
    )
    assert (len(item.title), item.url, item.project, item.state) == (500, "u", "g/p", "open")
    assert item.payload == {"ci": "failed", "ref": "g/p!2"}
    assert item.ref == "g/p!2"
    assert (item.first_seen_at, item.updated_at, item.resolved_at, item.seen_at) == (AT, AT, None, None)
    assert item.events == [ItemOpened("7:checks_failed:g/p!2", "gitlab", "checks_failed", "g/p!2")]


def test_refresh_takes_the_new_details():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(payload={"ci": "failed"}), at=AT)
    item.events.clear()
    item.refresh(reported(title="Fixed?", url="u2", project="p2", payload={"ci": "running"}), LATER)
    assert (item.title, item.url, item.project, item.updated_at) == ("Fixed?", "u2", "p2", LATER)
    assert (item.payload, item.state, item.events) == ({"ci": "running", "ref": "g/p!2"}, "open", [])


def test_closed_at_source_reopens_when_reported_again():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(), at=AT)
    item.events.clear()
    item.close_at_source(LATER)
    assert (item.state, item.resolved_at, item.payload["closed_by"]) == ("done", LATER, "source")
    assert item.events == [ItemClosed(None, "7:checks_failed:g/p!2", "g/p!2", "source")]
    item.events.clear()
    item.refresh(reported(), LATER)
    assert (item.state, item.resolved_at, "closed_by" in item.payload) == ("open", None, False)
    assert item.events == [ItemOpened("7:checks_failed:g/p!2", "gitlab", "checks_failed", "g/p!2")]


def test_dismissed_stays_dismissed_while_reported():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(), at=AT)
    item.id = 3
    item.events.clear()
    item.dismiss(LATER)
    assert (item.state, item.resolved_at, item.payload["closed_by"]) == ("done", LATER, "user")
    assert item.events == [ItemClosed(3, "7:checks_failed:g/p!2", "g/p!2", "user")]
    item.refresh(reported(payload={"ci": "success"}), LATER)
    assert (item.state, item.payload) == ("done", {"ci": "success", "ref": "g/p!2", "closed_by": "user"})


def test_dismissal_survives_a_short_gap_and_resets_on_report():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(), at=AT)
    item.dismiss(AT)
    item.events.clear()
    item.no_longer_reported(LATER)
    assert item.payload == {"ref": "g/p!2", "closed_by": "user", "missing_since": LATER.isoformat()}
    item.refresh(reported(payload={"ci": "running"}), LATER + timedelta(minutes=1))
    assert item.payload == {"ci": "running", "ref": "g/p!2", "closed_by": "user"}
    assert (item.state, item.resolved_at, item.events) == ("done", AT, [])
    item.no_longer_reported(LATER + timedelta(minutes=2))
    assert item.payload["missing_since"] == (LATER + timedelta(minutes=2)).isoformat()


def test_dismissal_is_forgotten_at_grace_boundary():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(), at=AT)
    item.dismiss(AT)
    item.events.clear()
    item.no_longer_reported(LATER)
    item.no_longer_reported(LATER + DISMISSAL_GRACE - timedelta(seconds=1))
    assert item.payload["closed_by"] == "user"
    item.no_longer_reported(LATER + DISMISSAL_GRACE)
    assert item.payload == {"ref": "g/p!2", "closed_by": "source"}
    assert item.events == []
    item.refresh(reported(), LATER + DISMISSAL_GRACE + timedelta(minutes=1))
    assert (item.state, item.resolved_at, item.payload) == ("open", None, {"ref": "g/p!2"})
    assert item.events == [ItemOpened("7:checks_failed:g/p!2", "gitlab", "checks_failed", "g/p!2")]


def test_source_closed_item_stays_source_closed_on_missing_poll():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(), at=AT)
    item.no_longer_reported(LATER)
    item.events.clear()
    item.no_longer_reported(LATER + DISMISSAL_GRACE)
    assert item.payload == {"ref": "g/p!2", "closed_by": "source"}
    assert item.events == []
    item.refresh(reported(), LATER + DISMISSAL_GRACE)
    assert (item.state, item.payload) == ("open", {"ref": "g/p!2"})


def test_snooze_window():
    assert snooze_until(AT, hours=4, until=None) == AT + timedelta(hours=4)
    assert snooze_until(AT, hours=4, until=LATER) == LATER
    assert snooze_until(AT, hours=1, until=AT + timedelta(days=90)) == AT + timedelta(days=90)
    for bad in (AT, AT - timedelta(minutes=1), AT + timedelta(days=90, seconds=1)):
        with pytest.raises(DomainValidationError, match="next 90 days"):
            snooze_until(AT, hours=4, until=bad)


def test_snooze_and_unsnooze():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(), at=AT)
    item.unsnooze()  # not snoozed: nothing changes
    assert item.state == "open"
    item.snooze(LATER)
    assert (item.state, item.snooze_until) == ("snoozed", LATER)
    item.unsnooze()
    assert (item.state, item.snooze_until) == ("open", None)
    item.dismiss(AT)
    item.unsnooze()
    assert item.state == "done"


def test_unread_until_seen_and_again_after_a_change_at_the_source():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(), at=AT)
    assert item.changed_at() == AT
    assert item.is_unread()
    item.mark_seen(LATER.replace(tzinfo=None))  # as SQLite returns it
    assert not item.is_unread()
    item.refresh(reported(payload={"updated_at": (LATER + timedelta(minutes=1)).isoformat()}), LATER)
    assert item.is_unread()
    item.payload = {"updated_at": "2026-11-17T09:00:00"}  # no timezone: UTC
    assert item.changed_at() == AT - timedelta(hours=1)
    item.payload = {"updated_at": "yesterday"}
    assert item.changed_at() == AT
    item.mark_seen(None)
    assert item.is_unread()


def test_check_action():
    item = AttentionItem.report(provider_id=7, source="gitlab", reported=reported(kind="ready_to_merge"), at=AT)
    item.check_action("merge", ITEM_RULES)
    with pytest.raises(DomainValidationError, match="'approve' is not available for this item"):
        item.check_action("approve", ITEM_RULES)


def test_a_draft_lasts_while_the_thread_does_not_move():
    thread = {"updated_at": "2026-11-17T10:00:00Z", "thread": [{"author": "Ana", "at": None, "text": "why?"}]}
    comment = reported(kind="notion_comment", ref="d1", payload=thread)
    item = AttentionItem.report(provider_id=7, source="notion_docs", reported=comment, at=AT)
    item.save_draft("  Because of X.  ", run_id=4, at=AT)
    agent = {"role": "agent", "text": "Because of X.", "at": AT.isoformat(), "run_id": 4}
    assert item.payload["draft"] == {
        "text": "Because of X.",
        "run_id": 4,
        "for": "2026-11-17T10:00:00Z",
        "messages": [agent],
    }
    item.refresh(comment, LATER)  # the same thread, polled again
    assert item.payload["draft"]["text"] == "Because of X."
    assert item.draft_messages() == [agent]  # the chat survives the poll too
    item.refresh(
        reported(kind="notion_comment", ref="d1", payload={**thread, "updated_at": "2026-11-17T11:00:00Z"}), LATER
    )
    assert "draft" not in item.payload  # a new comment: the draft no longer answers the thread
    assert item.draft_messages() == []
    with pytest.raises(DomainValidationError):
        item.save_draft("   ", run_id=4, at=AT)
    with pytest.raises(DomainValidationError):
        item.save_draft("x" * 2001, run_id=4, at=AT)


def test_feedback_and_each_draft_make_the_draft_chat():
    comment = reported(kind="notion_comment", ref="d1", payload={"updated_at": "2026-11-17T10:00:00Z"})
    item = AttentionItem.report(provider_id=7, source="notion_docs", reported=comment, at=AT)
    item.ask_redraft("  Answer in Italian.  ", at=AT)  # instructions before any draft
    assert item.payload["draft"] == {
        "messages": [{"role": "user", "text": "Answer in Italian.", "at": AT.isoformat()}],
        "for": "2026-11-17T10:00:00Z",
    }
    item.refresh(comment, LATER)
    assert len(item.draft_messages()) == 1  # your feedback survives a poll of the same thread
    item.save_draft("Prima bozza.", run_id=4, at=AT)
    item.save_draft("Prima bozza, rivista.", run_id=4, at=LATER)  # the same run saved again: it replaces its own
    item.ask_redraft("Shorter.", at=LATER)
    item.save_draft("Breve.", run_id=5, at=LATER)
    assert [(m["role"], m["text"]) for m in item.draft_messages()] == [
        ("user", "Answer in Italian."),
        ("agent", "Prima bozza, rivista."),
        ("user", "Shorter."),
        ("agent", "Breve."),
    ]
    assert (item.payload["draft"]["text"], item.payload["draft"]["run_id"]) == ("Breve.", 5)
    with pytest.raises(DomainValidationError):
        item.ask_redraft("  ", at=AT)
    with pytest.raises(DomainValidationError):
        item.ask_redraft("x" * 2001, at=AT)
    item.payload["draft"] = {"messages": "not a list"}
    assert item.draft_messages() == []
    item.payload["draft"] = {"messages": ["not a message", {"role": "user", "text": "kept"}]}
    assert item.draft_messages() == [{"role": "user", "text": "kept"}]
