"""Sessions commands: what ingest learned from the agent CLIs' own files, databases and processes.

Payload fields stay out of ``repr``: the bus logs a failing command, and they carry titles and paths.
"""

from dataclasses import dataclass
from dataclasses import field
from typing import Any

from charles.core.module.domain.commands import Command
from charles.modules.sessions.domain.model import LiveSession
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.domain.model import SessionTotals
from charles.modules.sessions.domain.model import TranscriptChunk


@dataclass(frozen=True)
class ApplySessionDelta(Command):
    """Merge one chunk of a transcript into its session and move the transcript's cursor past it.

    ``restart``: the source shrank and is read again from the start, so the session's usage is reset first.
    ``live_owns_status``: while the session's process is known, the transcript's status is ignored.
    ``state``: the reader's new cursor state, or ``None`` to keep it.
    ``chunk``: the bytes just read, archived with the session (after the old ones are dropped on a ``restart``).
    """

    cli: str
    external_id: str
    source: str
    key: str
    delta: SessionDelta = field(repr=False)
    offset: int
    size: int
    mtime: float
    state: dict[str, Any] | None = field(default=None, repr=False)
    restart: bool = False
    live_owns_status: bool = False
    chunk: TranscriptChunk | None = field(default=None, repr=False)


@dataclass(frozen=True)
class ApplySessionTotals(Command):
    """Bring sessions to the running totals their CLI reports and record how far its source was read.

    ``last_updated_ms`` goes into the cursor's state: the next pass reads what changed after it.
    """

    cli: str
    source: str
    key: str
    sessions: tuple[SessionTotals, ...] = field(repr=False)
    last_updated_ms: int


@dataclass(frozen=True)
class ArchiveSnapshot(Command):
    """Replace what is archived of a session with a snapshot of it (opencode, whose parts change in place).

    ``version``: the source's last update the snapshot shows; ``chunk``: the snapshot, or ``None`` when it is empty.
    """

    cli: str
    external_id: str
    version: int
    chunk: TranscriptChunk | None = field(repr=False)


@dataclass(frozen=True)
class BackfillTranscript(Command):
    """Archive the opening bytes of a session's source, read before Charles archived transcripts."""

    session_id: int
    chunk: TranscriptChunk = field(repr=False)


@dataclass(frozen=True)
class CompactTranscript(Command):
    """Replace the chunks of a session's archive starting at ``starts`` with ``chunks``: the same bytes, fewer rows."""

    session_id: int
    starts: tuple[int, ...]
    chunks: tuple[TranscriptChunk, ...] = field(repr=False)


@dataclass(frozen=True)
class ForgetTranscripts(Command):
    """Drop the archived transcripts of these sessions (past the retention). Returns how many."""

    session_ids: tuple[int, ...]


@dataclass(frozen=True)
class MarkLive(Command):
    """The sessions of ``cli`` whose process runs now: online; every other online session of ``cli``: offline."""

    cli: str
    live: tuple[LiveSession, ...] = field(repr=False)


@dataclass(frozen=True)
class SendSessionInput(Command):
    """Type into a session's terminal: ``choice``, an option of what it asks (from 1), and/or ``text``, submitted.

    ``InvalidOperationError`` when the session is not running, working, or someone is typing in it.
    """

    session_id: int
    text: str | None = field(default=None, repr=False)
    choice: int | None = None


@dataclass(frozen=True)
class CloseSessionTerminal(Command):
    """End a session that runs in Charles' terminal (its CLI exits; a run in it ends with it)."""

    session_id: int
