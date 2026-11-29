"""Inbox schemas."""

from typing import Any

from pydantic import BaseModel
from pydantic import Field

from charles.interfaces.rest.runs.schemas.run import RunOut
from charles.interfaces.rest.schemas import UtcDatetime
from charles.interfaces.rest.sessions.schemas.sessions import SessionOut
from charles.modules.inbox.domain.model import DRAFT_MAX


class ItemOut(BaseModel):
    """An attention item."""

    id: int
    source: str
    kind: str
    title: str
    url: str | None
    project: str | None
    state: str
    snooze_until: UtcDatetime
    payload: dict[str, Any]
    first_seen_at: UtcDatetime
    updated_at: UtcDatetime
    run: RunOut | None
    # Its latest run reviewed the current head and found nothing to report: Approve is the next step.
    review_clean: bool
    actions: list[str]
    unread: bool
    # How the item reads, from the catalog and its provider's adapter: the console never names a provider.
    source_name: str
    brand: str | None
    kind_label: str
    session_label: str
    urgency: int
    work: str
    tab: str
    blocking: bool
    short_ref: str | None
    group_key: str | None


class Inbox(BaseModel):
    """Everything that needs the user, in one place."""

    items: list[ItemOut]
    snoozed: list[ItemOut]
    sessions: list[SessionOut]


class ActionIn(BaseModel):
    """Input of a fast action (new Notion status, or reply text)."""

    status: str | None = Field(default=None, max_length=100)
    text: str | None = Field(default=None, max_length=2000)


class DraftIn(BaseModel):
    """A reply an agent drafted in a Charles run (``charles draft``): it goes on the item the run started from."""

    run_id: int
    text: str = Field(min_length=1, max_length=DRAFT_MAX)


class RedraftIn(BaseModel):
    """Draft again: ``current`` is the reply box as you left it (your edits included), ``feedback`` what to change."""

    current: str | None = Field(default=None, max_length=DRAFT_MAX)
    feedback: str | None = Field(default=None, max_length=DRAFT_MAX)


class SnoozeIn(BaseModel):
    """Hide an item until ``until``, or for ``hours`` (default 4) when no time is given."""

    hours: int = Field(default=4, ge=1, le=24 * 30)
    until: UtcDatetime = None


class SeenIn(BaseModel):
    """Mark items as seen (read) or not."""

    ids: list[int] = Field(min_length=1, max_length=500)
    seen: bool = True
