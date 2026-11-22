"""Inbox command handlers, with an in-memory repository."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from charles.core.clock import now
from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import NotFoundError
from charles.modules.inbox.domain.commands import DismissItem
from charles.modules.inbox.domain.commands import MarkItemsSeen
from charles.modules.inbox.domain.commands import ReconcileItems
from charles.modules.inbox.domain.commands import SnoozeItem
from charles.modules.inbox.domain.commands import UnsnoozeItem
from charles.modules.inbox.domain.events import ItemClosed
from charles.modules.inbox.domain.events import ItemOpened
from charles.modules.inbox.domain.model import DISMISSAL_GRACE
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.inbox.domain.model import Reported
from charles.modules.inbox.service.handlers import command_handlers as handlers
from tests.modules.inbox.fakes import InMemoryItems
from tests.utils.fakes import FakeUnitOfWork

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
A = Reported("review_requested", "g/p!1", "A")
B = Reported("checks_failed", "g/p!2", "B")


def reconcile(uow, *reported, provider_id=7, at=AT):
    return handlers.reconcile_items(ReconcileItems(provider_id, "gitlab", tuple(reported), at), uow)


def states(uow):
    return {i.fingerprint: (i.state, i.payload.get("closed_by")) for i in uow.repository.items}


def test_reconcile_adds_updates_closes_and_reopens():
    uow = FakeUnitOfWork(InMemoryItems())
    assert reconcile(uow, A, B) == 2
    assert [type(e) for e in uow.collect_new_events()] == [ItemOpened, ItemOpened]
    assert reconcile(uow, A, Reported("checks_failed", "g/p!2", "B again")) == 0
    assert uow.repository.items[1].title == "B again"
    assert uow.collect_new_events() == []
    uow.repository.items[0].dismiss(AT)
    uow.collect_new_events()
    later = AT + timedelta(minutes=5)
    assert reconcile(uow, A, at=later) == 0
    assert states(uow) == {"7:review_requested:g/p!1": ("done", "user"), "7:checks_failed:g/p!2": ("done", "source")}
    assert uow.collect_new_events() == [ItemClosed(2, "7:checks_failed:g/p!2", "g/p!2", "source")]
    assert reconcile(uow, at=later) == 0  # first miss: dismissal survives
    assert states(uow)["7:review_requested:g/p!1"] == ("done", "user")
    assert uow.collect_new_events() == []
    assert reconcile(uow, at=later + DISMISSAL_GRACE) == 0
    assert uow.collect_new_events() == []
    assert states(uow)["7:review_requested:g/p!1"] == ("done", "source")  # gone long enough
    assert reconcile(uow, A, B, at=later + DISMISSAL_GRACE + timedelta(minutes=1)) == 0
    assert states(uow)["7:checks_failed:g/p!2"] == ("open", None)  # it came back
    assert states(uow)["7:review_requested:g/p!1"] == ("open", None)  # the same problem again: shown again
    assert uow.committed == 6


def test_reconcile_short_gap_keeps_dismissal_and_clears_missing_since():
    row = item()
    uow = FakeUnitOfWork(InMemoryItems(row))
    row.dismiss(AT)
    row.events.clear()
    reconcile(uow, at=AT + timedelta(minutes=5))
    assert row.payload["missing_since"] == (AT + timedelta(minutes=5)).isoformat()
    reconcile(uow, A, at=AT + timedelta(minutes=10))
    assert (row.state, row.resolved_at, row.payload) == ("done", AT, {"ref": "g/p!1", "closed_by": "user"})
    assert uow.collect_new_events() == []


def test_reconcile_long_gap_reopens_dismissal():
    row = item()
    uow = FakeUnitOfWork(InMemoryItems(row))
    row.dismiss(AT)
    row.events.clear()
    reconcile(uow, at=AT + timedelta(minutes=5))
    reconcile(uow, at=AT + timedelta(minutes=5) + DISMISSAL_GRACE)
    assert row.payload == {"ref": "g/p!1", "closed_by": "source"}
    reconcile(uow, A, at=AT + timedelta(minutes=6) + DISMISSAL_GRACE)
    assert (row.state, row.resolved_at, row.payload) == ("open", None, {"ref": "g/p!1"})
    assert uow.collect_new_events() == [ItemOpened(row.fingerprint, "gitlab", A.kind, A.ref)]


def test_a_dismissed_item_stays_dismissed_while_the_source_keeps_reporting_it():
    uow = FakeUnitOfWork(InMemoryItems())
    reconcile(uow, A)
    uow.repository.items[0].dismiss(AT)
    for minutes in (5, 10):
        reconcile(uow, A, at=AT + timedelta(minutes=minutes))
        assert states(uow)["7:review_requested:g/p!1"] == ("done", "user")


def test_reconcile_only_touches_the_provider_items():
    other = AttentionItem.report(provider_id=8, source="notion_tasks", reported=A, at=AT)
    other.id = 1
    uow = FakeUnitOfWork(InMemoryItems(other))
    assert reconcile(uow, B) == 1
    assert other.state == "open"


def item(**fields):
    row = AttentionItem.report(provider_id=7, source="gitlab", reported=A, at=AT)
    row.id = 1
    for key, value in fields.items():
        setattr(row, key, value)
    row.events.clear()
    return row


def test_dismiss_snooze_unsnooze():
    row = item()
    uow = FakeUnitOfWork(InMemoryItems(row))
    handlers.snooze_item(SnoozeItem(1, hours=2), uow)
    assert row.state == "snoozed"
    assert now() + timedelta(hours=1) < row.snooze_until <= now() + timedelta(hours=2)
    handlers.unsnooze_item(UnsnoozeItem(1), uow)
    assert (row.state, row.snooze_until) == ("open", None)
    handlers.dismiss_item(DismissItem(1), uow)
    assert (row.state, row.payload["closed_by"]) == ("done", "user")
    assert uow.collect_new_events() == [ItemClosed(1, row.fingerprint, "g/p!1", "user")]
    assert uow.committed == 3


def test_snooze_checks_the_time_before_the_item():
    uow = FakeUnitOfWork(InMemoryItems())
    with pytest.raises(DomainValidationError):
        handlers.snooze_item(SnoozeItem(999, until=now() - timedelta(minutes=1)), uow)
    with pytest.raises(NotFoundError, match="Item not found"):
        handlers.snooze_item(SnoozeItem(999), uow)
    for command, handler in (
        (DismissItem(999), handlers.dismiss_item),
        (UnsnoozeItem(999), handlers.unsnooze_item),
    ):
        with pytest.raises(NotFoundError):
            handler(command, uow)
    assert uow.committed == 0


def test_mark_seen_ignores_unknown_ids():
    row = item()
    uow = FakeUnitOfWork(InMemoryItems(row))
    handlers.mark_items_seen(MarkItemsSeen((1, 999)), uow)
    assert row.seen_at is not None
    assert not row.is_unread()
    handlers.mark_items_seen(MarkItemsSeen((1,), seen=False), uow)
    assert row.seen_at is None
    assert uow.committed == 2
