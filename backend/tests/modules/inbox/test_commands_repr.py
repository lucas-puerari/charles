"""Inbox commands keep their payload out of logs."""

from datetime import UTC
from datetime import datetime

from charles.modules.inbox.domain.commands import ReconcileItems
from charles.modules.inbox.domain.commands import RunItemAction


def test_payloads_are_not_in_repr():
    reconcile = repr(ReconcileItems(provider_id=1, source="gitlab", reported=(), at=datetime(2026, 1, 1, tzinfo=UTC)))
    assert "reported" not in reconcile
    action = repr(RunItemAction(item_id=3, action="reply", config={"host": "h"}, text="secret reply"))
    assert "secret reply" not in action
    assert "host" not in action
    assert "item_id=3" in action
