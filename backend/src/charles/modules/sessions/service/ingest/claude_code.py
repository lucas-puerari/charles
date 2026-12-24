"""Incremental reader of Claude Code transcripts (``~/.claude/projects/*/*.jsonl``).

Reads only complete lines from the last byte offset, keeps metadata and usage
counters, and archives the lines as they are (``service.archive``). Claude Code writes one line per
content block, each repeating the same ``usage``: requests are deduplicated by
``message.id``.
"""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from datetime import datetime
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.integrations.agent_cli.context import Price
from charles.integrations.agent_cli.context import lookup
from charles.modules.sessions import views
from charles.modules.sessions.domain.commands import ApplySessionDelta
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.service import archive

log = logging.getLogger(__name__)

CLI = "claude"
SOURCE = "claude"
CHUNK_BYTES = 32 * 1024 * 1024
RECENT_IDS = 256
# Bytes at each end of what was read that tell a rewritten transcript (:func:`rewritten`).
FINGERPRINT_BYTES = 4096
_PREFILTER = (b'"assistant"', b'"user"', b'"ai-title"')
_RUNNING_STOPS = {"tool_use", "pause_turn"}
HEADLESS_ENTRYPOINT = "sdk-cli"  # ``claude -p`` and SDK runs; interactive sessions say "cli"


@dataclass(frozen=True)
class Record:
    """The metadata Charles keeps from one transcript line."""

    kind: str  # "request" | "prompt" | "title" | "activity"
    ts: datetime | None = None
    cwd: str | None = None
    message_id: str | None = None
    model: str | None = None
    usage: dict[str, Any] | None = None
    stop_reason: str | None = None
    title: str | None = None
    headless: bool = False
    # A subagent's request (in the same transcript): it does not fill the main conversation's context.
    sidechain: bool = False


def _ts(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _is_prompt(message: object) -> bool:
    """A real user prompt, not a tool result or injected meta content."""
    if not isinstance(message, dict):
        return False
    content = message.get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        types = {b.get("type") for b in content if isinstance(b, dict)}
        return "text" in types and "tool_result" not in types
    return False


def parse_line(raw: bytes) -> Record | None:
    """Turn one JSONL line into a :class:`Record`, or ``None`` if irrelevant."""
    if not any(p in raw for p in _PREFILTER):
        return None
    try:
        obj = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    kind = obj.get("type")
    ts, cwd = _ts(obj.get("timestamp")), obj.get("cwd")
    cwd = cwd if isinstance(cwd, str) else None
    headless = obj.get("entrypoint") == HEADLESS_ENTRYPOINT
    if kind == "ai-title":
        title = obj.get("aiTitle")
        return Record("title", title=title) if isinstance(title, str) and title else None
    message = obj.get("message")
    if kind == "assistant" and isinstance(message, dict):
        usage = message.get("usage")
        model = message.get("model")
        return Record(
            "request",
            ts=ts,
            cwd=cwd,
            message_id=message.get("id") or obj.get("requestId"),
            model=model if isinstance(model, str) and not model.startswith("<") else None,
            usage=usage if isinstance(usage, dict) else None,
            stop_reason=message.get("stop_reason"),
            headless=headless,
            sidechain=bool(obj.get("isSidechain")),
        )
    if kind == "user":
        sidechain = obj.get("isSidechain") or obj.get("isMeta")
        if not sidechain and _is_prompt(message):
            return Record("prompt", ts=ts, cwd=cwd, headless=headless)
        return Record("activity", ts=ts, cwd=cwd, headless=headless)
    return None


def _local_day(ts: datetime) -> date:
    return ts.astimezone().date()


def fold(
    records: list[Record], delta: SessionDelta, recent_ids: deque[str], prices: Mapping[str, Price] | None = None
) -> None:
    """Accumulate records into ``delta``; ``recent_ids`` dedupes repeated usage.

    ``prices``: by model, from the CLIs' catalogs (``context.prices``); a request of a model they price costs that.
    """
    for rec in records:
        if rec.kind == "title":
            delta.title = rec.title
            continue
        delta.headless = delta.headless or rec.headless
        if rec.cwd and not delta.project_dir:
            delta.project_dir = rec.cwd
        if rec.ts is None:
            continue
        delta.see(rec.ts)
        if rec.kind == "prompt":
            delta.usage_for(_local_day(rec.ts)).turns += 1
            delta.set_status("running", rec.ts)
        elif rec.kind == "request":
            if rec.model:
                delta.model = rec.model
            if rec.stop_reason:
                delta.set_status("running" if rec.stop_reason in _RUNNING_STOPS else "idle", rec.ts)
            if rec.usage is not None and not rec.sidechain:
                delta.context_tokens = sum(
                    int(rec.usage.get(k) or 0)
                    for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
                )
            if rec.usage is None or (rec.message_id and rec.message_id in recent_ids):
                continue
            if rec.message_id:
                recent_ids.append(rec.message_id)
            u = delta.usage_for(_local_day(rec.ts))
            u.requests += 1
            u.tokens_in += int(rec.usage.get("input_tokens") or 0)
            u.tokens_out += int(rec.usage.get("output_tokens") or 0)
            u.cache_read += int(rec.usage.get("cache_read_input_tokens") or 0)
            u.cache_write += int(rec.usage.get("cache_creation_input_tokens") or 0)
            price = lookup(rec.model or delta.model, prices or {})
            if price is not None:
                u.cost += price.cost(
                    int(rec.usage.get("input_tokens") or 0),
                    int(rec.usage.get("output_tokens") or 0),
                    int(rec.usage.get("cache_read_input_tokens") or 0),
                    int(rec.usage.get("cache_creation_input_tokens") or 0),
                )


def fingerprint(head: bytes, tail: bytes) -> str:
    """Of a source read up to an offset: its first and last :data:`FINGERPRINT_BYTES` before the offset."""
    return hashlib.blake2b(head + b"\0" + tail, digest_size=16).hexdigest()


def file_fingerprint(path: Path, offset: int) -> str:
    """:func:`fingerprint` of ``path`` read up to ``offset``."""
    size = min(offset, FINGERPRINT_BYTES)
    with path.open("rb") as fh:
        head = fh.read(size)
        fh.seek(offset - size)
        return fingerprint(head, fh.read(size))


def rewritten(path: Path, offset: int, state: Mapping[str, Any]) -> bool:
    """The bytes read so far changed since (the CLI rewrote the file): it is read again from the start.

    A file that shrank says so by its size; one rewritten and grown keeps a size past the offset but not the bytes.
    A cursor without a fingerprint (older than this check) is taken as it is.
    """
    known = state.get("fingerprint")
    return offset > 0 and known is not None and known != file_fingerprint(path, offset)


def read_complete_lines(path: Path, offset: int, limit: int) -> tuple[bytes, int]:
    """Read up to ``limit`` bytes from ``offset``; return the whole lines, as they are in the file, and the new offset.

    A trailing partial line (still being written) is left for the next pass. A
    single line longer than ``limit`` doubles the read size so it cannot stall.
    """
    with path.open("rb") as fh:
        while True:
            fh.seek(offset)
            data = fh.read(limit)
            end = data.rfind(b"\n")
            if end >= 0:
                return data[: end + 1], offset + end + 1
            if len(data) < limit:
                return b"", offset
            limit *= 2


def is_current(database: Database, path: Path) -> bool:
    """True when the transcript has not changed since the last pass (see ``IngestCursor.is_current``)."""
    stat = path.stat()
    with database.session() as db:
        return views.get_cursor(db, SOURCE, str(path)).is_current(stat.st_size, stat.st_mtime)


def ingest_file(database: Database, path: Path, bus: MessageBus, prices: Mapping[str, Price] | None = None) -> bool:
    """Ingest new lines of one transcript, as one command. Returns True if more data is pending."""
    stat = path.stat()
    with database.session() as db:
        cur = views.get_cursor(db, SOURCE, str(path))
        moved = views.moved(db, CLI, path.stem, str(path))
    offset, state = cur.offset, dict(cur.state or {})
    restart = moved or stat.st_size < offset or rewritten(path, offset, state)
    if restart:
        log.info("transcript moved, shrank or was rewritten, re-reading from start: %s", path)
        offset, state = 0, {}
    raw, new_offset = read_complete_lines(path, offset, CHUNK_BYTES)
    lines = raw.splitlines()
    recent: deque[str] = deque(state.get("recent_ids", []), maxlen=RECENT_IDS)
    records = [r for r in map(parse_line, lines) if r is not None]
    delta = SessionDelta(source_path=str(path))
    fold(records, delta, recent, prices)
    state["recent_ids"] = list(recent)
    state["fingerprint"] = file_fingerprint(path, new_offset)
    bus.handle(
        ApplySessionDelta(
            cli=CLI,
            external_id=path.stem,
            source=SOURCE,
            key=str(path),
            delta=delta,
            offset=new_offset,
            size=stat.st_size,
            mtime=stat.st_mtime,
            state=state,
            restart=restart,
            live_owns_status=True,  # hooks own live status; transcripts only add usage and history
            chunk=archive.pack(raw, offset),
        )
    )
    return new_offset < stat.st_size and bool(lines)


def transcript_paths(claude_dir: Path) -> list[Path]:
    """All top-level session transcripts, oldest first."""
    projects = claude_dir / "projects"
    if not projects.is_dir():
        return []
    return sorted(projects.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime)


def scan(database: Database, claude_dir: Path, bus: MessageBus, prices: Mapping[str, Price] | None = None) -> int:
    """One pass over every transcript (``prices``: see :func:`fold`). Returns the number of files that changed.

    A file that fails is logged and skipped: the ones after it are still read.
    """
    changed = 0
    for path in transcript_paths(claude_dir):
        try:
            changed += _ingest_until_done(database, path, bus, prices)
        except OSError as exc:
            log.warning("cannot read %s: %s", path, exc)
        except Exception:
            log.exception("cannot ingest %s", path)
    return changed


def _ingest_until_done(
    database: Database, path: Path, bus: MessageBus, prices: Mapping[str, Price] | None = None
) -> int:
    """Read one transcript to its end. Returns 1 if it had changed, else 0."""
    if is_current(database, path):
        return 0
    while ingest_file(database, path, bus, prices):
        pass
    return 1
