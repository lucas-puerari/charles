"""Upkeep of the transcript archive, one step per worker pass: backfill, compaction, retention.

- Backfill: the bytes Charles read before it archived transcripts are copied from the files still on disk, a slice
  per transaction and a budget per pass, so the console never waits long on the database.
- Compaction: the ingest archives what each pass read, a few lines at a time; once a session is quiet its chunks
  are merged into fewer, larger ones, which compress better and read faster.
- Retention: the archive of a session the console does not show goes once it has been quiet for ``retention_days``.

It runs on the worker's slow loop before the scans: the only thread that writes chunks and cursors.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta
import logging
from pathlib import Path

from sqlalchemy import text

from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.modules.sessions import views
from charles.modules.sessions.domain.commands import BackfillTranscript
from charles.modules.sessions.domain.commands import CompactTranscript
from charles.modules.sessions.domain.commands import ForgetTranscripts
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest.codex import read_bytes

log = logging.getLogger(__name__)

FILE_CLIS = ("claude", "pi", "codex")
"""The CLIs whose sessions are files read by offset (opencode's are archived whole, see ``ingest.opencode``)."""
SLICE = 32 * 1024 * 1024
"""Bytes backfilled per transaction."""
BUDGET = 256 * 1024 * 1024
"""Bytes backfilled per pass."""
MIN_CHUNKS = 8
"""A quiet session's archive with more chunks than this is compacted."""
QUIET = timedelta(minutes=10)
MERGED = 64 * 1024 * 1024
"""Raw bytes a compacted chunk holds at most."""
COMPACT_BATCH = 10


@dataclass(frozen=True)
class Done:
    """What one pass did: bytes backfilled, sessions compacted, archives forgotten."""

    backfilled: int = 0
    compacted: int = 0
    forgotten: int = 0


def step(database: Database, bus: MessageBus, clis: Collection[str], retention_days: int, now: datetime) -> Done:
    """One pass of upkeep over the enabled ``clis``; ``retention_days`` 0 keeps every archive."""
    expired = now - timedelta(days=retention_days) if retention_days > 0 else None
    forgotten = forget(database, bus, expired) if expired is not None else 0
    backfilled = backfill(database, bus, [c for c in FILE_CLIS if c in clis], expired)
    if backfilled:  # a backfill can write gigabytes: give the write-ahead log back to the disk
        with database.engine.connect() as conn:
            conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
    compacted = compact(database, bus, now - QUIET)
    return Done(backfilled, compacted, forgotten)


def _opening(path: Path, until: int) -> bytes | None:
    """The first ``until`` bytes of a source as its CLI wrote them; ``None`` when it is gone or shorter now."""
    try:
        if path.suffix == ".zst":
            data = read_bytes(path)[:until]
        else:
            with path.open("rb") as fh:
                data = fh.read(until)
    except OSError:
        return None
    return data if len(data) == until else None  # shorter: rewritten, the ingest reads it again from the start


def backfill(database: Database, bus: MessageBus, clis: Collection[str], expired_before: datetime | None = None) -> int:
    """Archive the bytes read before the archive existed, from the files still on disk. Returns the bytes copied.

    Not those the retention drops anyway (``expired_before``, see ``views.unarchived``).
    """
    with database.session() as db:
        pending = views.unarchived(db, clis, expired_before)
    copied = 0
    for item in pending:
        if copied >= BUDGET:
            break
        data = _opening(Path(item.source_path), item.until)
        if data is None:
            continue
        for start in range(0, len(data), SLICE):
            chunk = archive.pack(data[start : start + SLICE], start)
            assert chunk is not None  # ruff: ignore[assert] - a slice of a non-empty range is never empty
            bus.handle(BackfillTranscript(session_id=item.session_id, chunk=chunk))
        copied += len(data)
    return copied


def _runs(rows: list[tuple[int, int, int, bytes]]) -> list[list[tuple[int, int, int, bytes]]]:
    """Consecutive chunks (each starting where the last ended), up to :data:`MERGED` raw bytes per run."""
    runs: list[list[tuple[int, int, int, bytes]]] = []
    for row in rows:
        last = runs[-1] if runs else None
        if last is not None and last[-1][1] == row[0] and sum(r[2] for r in last) + row[2] <= MERGED:
            last.append(row)
        else:
            runs.append([row])
    return runs


def compact(database: Database, bus: MessageBus, quiet_before: datetime) -> int:
    """Merge the chunks of quiet sessions' archives. Returns how many sessions were compacted."""
    with database.session() as db:
        sessions = views.compactable(db, quiet_before, MIN_CHUNKS, COMPACT_BATCH)
    compacted = 0
    for session_id in sessions:
        with database.session() as db:
            rows = views.chunks(db, session_id)
        merged = [run for run in _runs(rows) if len(run) > 1]
        if not merged:  # chunks too large to merge further: nothing to gain
            continue
        starts = tuple(r[0] for run in merged for r in run)
        packed = tuple(archive.pack(archive.unpack([r[3] for r in run]), run[0][0]) for run in merged)
        bus.handle(CompactTranscript(session_id=session_id, starts=starts, chunks=tuple(c for c in packed if c)))
        compacted += 1
    return compacted


def forget(database: Database, bus: MessageBus, before: datetime) -> int:
    """Drop the archives of sessions the console does not show, quiet since ``before``. Returns how many."""
    with database.session() as db:
        expired = views.expired_transcripts(db, before)
    if not expired:
        return 0
    forgotten: int = bus.handle(ForgetTranscripts(session_ids=tuple(expired)))
    log.info("forgot the archived transcripts of %d sessions quiet since %s", forgotten, before.date())
    return forgotten
