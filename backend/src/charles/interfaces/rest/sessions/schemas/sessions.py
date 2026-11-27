"""Sessions schemas: a session, a page of sessions, its filters, a page of its conversation and its changes."""

from typing import Literal

from pydantic import BaseModel
from pydantic import Field

from charles.interfaces.rest.schemas import UtcDatetime
from charles.modules.sessions.domain.model import Source
from charles.modules.sessions.domain.model import Trigger
from charles.modules.sessions.views import SessionListing


class SessionOut(BaseModel):
    """A session as shown in the console."""

    id: int
    cli: str
    external_id: str
    project_dir: str | None
    title: str | None
    model: str | None
    status: str
    online: bool
    origin: str
    started_at: UtcDatetime
    last_event_at: UtcDatetime
    turns: int
    requests: int
    tokens_in: int
    tokens_out: int
    cache_read: int
    cache_write: int
    cost: float
    # Tokens the last request sent: how full the context is now (0 until a request is seen).
    context_tokens: int
    # How many tokens the model's context holds, from the CLIs' model catalogs; null when unknown.
    context_window: int | None = None
    resume_command: str | None
    activity: Literal["online", "active", "offline"]
    # Runs in Charles' terminal: the console can answer it and end it. Otherwise the console only reads it.
    controllable: bool
    trigger: Trigger
    source: Source
    schedule_id: int | None = None
    # Only for an untitled session: the first prompt typed in it, read now from its CLI's files or Charles' archive.
    first_prompt: str | None = None


_FROM_LISTING = {"trigger", "source", "schedule_id", "first_prompt", "context_window"}


def to_out(
    listing: SessionListing, *, first_prompt: str | None = None, context_window: int | None = None
) -> SessionOut:
    """A session as listed (with its trigger, source and schedule) in its wire shape.

    ``context_window`` is dropped when the context already holds more: the catalog is wrong for this setup.
    """
    row = listing.session
    fields = {name: getattr(row, name) for name in SessionOut.model_fields if name not in _FROM_LISTING}
    return SessionOut.model_validate(
        {
            **fields,
            "trigger": listing.trigger,
            "source": listing.source,
            "schedule_id": listing.schedule_id,
            "first_prompt": first_prompt,
            "context_window": context_window if context_window and context_window >= row.context_tokens else None,
        }
    )


class SessionPage(BaseModel):
    """Paginated sessions."""

    items: list[SessionOut]
    total: int


class SessionFilter(BaseModel):
    """Query parameters of ``GET /api/sessions``."""

    online: bool | None = None
    cli: str | None = None
    status: str | None = None
    project: str | None = None  # a repository's path: its sessions and those of Charles' run worktrees in it
    trigger: Trigger | None = None
    source: Source | None = None
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class ConversationEntry(BaseModel):
    """One step of a session's conversation, read from the CLI's files or Charles' archive."""

    kind: Literal["user", "assistant", "thinking", "tool_call", "tool_result", "system"]
    ts: UtcDatetime
    text: str
    tool: str | None
    is_error: bool
    truncated: bool


class ConversationPage(BaseModel):
    """A page of a conversation; ``available`` is false (with a ``reason``) when its source cannot be read."""

    items: list[ConversationEntry]
    total: int
    available: bool
    reason: str | None


class FileChangeOut(BaseModel):
    """A file the session changed: lines added and removed, and its diff from the first hunk on.

    ``patch`` is null for a binary file or a diff too large to show.
    """

    path: str
    status: Literal["added", "modified", "deleted"]
    added: int
    removed: int
    binary: bool
    patch: str | None


class ChangesOut(BaseModel):
    """What a session changed in its folder, read with git now and never stored.

    ``base``: ``run`` against the commit the run started from (its commits count), ``head`` against the last commit
    (uncommitted changes only). ``available`` is false (with a ``reason``) when git cannot tell.
    """

    available: bool
    reason: str | None
    base: Literal["run", "head"] | None
    files: list[FileChangeOut]
    truncated: bool


class SessionInput(BaseModel):
    """What to type into a session's terminal: an option of what it asks (from 1), a message, or both."""

    choice: int | None = Field(default=None, ge=1, le=9)
    text: str | None = Field(default=None, max_length=20_000)


class ScreenOptionOut(BaseModel):
    """An option a session's screen offers: its number picks it."""

    number: int
    label: str
    detail: str | None


class ScreenOut(BaseModel):
    """What a session in Charles' terminal shows now (read now, never stored): its last lines and the options."""

    text: str
    options: list[ScreenOptionOut]
