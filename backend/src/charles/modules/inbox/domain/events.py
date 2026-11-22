"""Inbox events (no handlers yet: decisions on an item will close with it)."""

from dataclasses import dataclass

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class ItemOpened(Event):
    """A provider reports an item for the first time, or again after it had stopped (``fingerprint``: its identity)."""

    fingerprint: str
    source: str
    kind: str
    ref: str


@dataclass(frozen=True)
class ItemClosed(Event):
    """An item is done: the source stopped reporting it (``closed_by="source"``) or you dismissed it (``"user"``)."""

    item_id: int | None
    fingerprint: str
    ref: object
    closed_by: str
