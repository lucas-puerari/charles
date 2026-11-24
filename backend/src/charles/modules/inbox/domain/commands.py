"""Inbox commands.

Payload fields stay out of ``repr``: the bus logs a failing command, and they carry item payloads, provider
configuration and the text of replies.
"""

from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
from typing import Any

from charles.core.module.domain.commands import Command
from charles.modules.inbox.domain.model import Reported


@dataclass(frozen=True)
class ReconcileItems(Command):
    """Make the items of ``provider_id`` match what it ``reported`` at ``at``. Returns how many items are new.

    New ones are added; those it still reports are updated (one the source had closed reopens, one you
    dismissed stays dismissed); those it no longer reports are closed. A dismissal is forgotten only after
    the item has been missing for the dismissal grace period, so a brief reporting gap does not reopen it.
    """

    provider_id: int
    source: str
    reported: tuple[Reported, ...] = field(repr=False)
    at: datetime


@dataclass(frozen=True)
class DismissItem(Command):
    """Mark an item done; it stays dismissed while the source keeps reporting it."""

    item_id: int


@dataclass(frozen=True)
class SnoozeItem(Command):
    """Hide an item until ``until``, or for ``hours`` when no time is given (within 90 days)."""

    item_id: int
    hours: int = 4
    until: datetime | None = None


@dataclass(frozen=True)
class UnsnoozeItem(Command):
    """Bring a snoozed item back now."""

    item_id: int


@dataclass(frozen=True)
class MarkItemsSeen(Command):
    """Mark items read (seen now) or unread; unknown ids are ignored."""

    item_ids: tuple[int, ...]
    seen: bool = True


@dataclass(frozen=True)
class SaveItemDraft(Command):
    """Keep a reply an agent drafted (``run_id``) on the item, for you to edit and send."""

    item_id: int
    text: str = field(repr=False)
    run_id: int | None = None


@dataclass(frozen=True)
class AskItemRedraft(Command):
    """Your feedback on the item's draft, kept in the draft's chat for the run that drafts again."""

    item_id: int
    feedback: str = field(repr=False)


@dataclass(frozen=True)
class RunItemAction(Command):
    """Approve, merge, rebase, retry, change a status or reply, through the provider's CLI, as you.

    ``config`` is the runtime config of the item's provider (host, status property); ``provider_kind`` picks
    the rate limit bucket (the item's source when it has no provider).
    """

    item_id: int
    action: str
    provider_kind: str | None = None
    config: dict[str, Any] | None = field(default=None, repr=False)
    status: str | None = None
    text: str | None = field(default=None, repr=False)
