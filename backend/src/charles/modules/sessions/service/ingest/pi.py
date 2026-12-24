"""pi sessions: usage and history from its transcripts, online state from its running processes.

pi writes one transcript per session, ``~/.pi/agent/sessions/<encoded cwd>/<timestamp>_<session id>.jsonl``,
with a ``session`` header (cwd), ``session_info`` lines (its name), ``model_change`` lines and ``message`` lines
whose assistant messages carry ``usage`` (tokens and cost) and a ``stopReason``. Like the Claude Code reader, only
complete lines from the last byte offset are read and no message content is ever stored.

pi keeps no registry of running sessions: a session is online while a ``pi`` process runs in its working
directory and its transcript is the most recent one there.
"""

from collections.abc import Mapping
from datetime import date
from datetime import datetime
import json
import logging
from pathlib import Path
from typing import Any

from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.modules.sessions import views
from charles.modules.sessions.domain.commands import ApplySessionDelta
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest.claude_code import file_fingerprint
from charles.modules.sessions.service.ingest.claude_code import read_complete_lines
from charles.modules.sessions.service.ingest.claude_code import rewritten
from charles.modules.sessions.service.ingest.processes import Live
from charles.modules.sessions.service.ingest.processes import by_cwd
from charles.modules.sessions.service.ingest.processes import mark_live
from charles.modules.sessions.service.ingest.processes import running

log = logging.getLogger(__name__)

CLI = "pi"
SOURCE = "pi"
CHUNK_BYTES = 32 * 1024 * 1024
_PREFILTER = (b'"session"', b'"model_change"', b'"message"', b'"session_info"')
_RUNNING_STOPS = {"toolUse"}
_ERROR_STOPS = {"error"}


def session_id(path: Path) -> str:
    """``2026-11-17T17-39-48-774Z_<id>.jsonl`` -> ``<id>`` (the id pi was started with, if any)."""
    return path.stem.partition("_")[2] or path.stem


def encode_cwd(cwd: str) -> str:
    """The folder pi keeps a working directory's sessions in: ``/a/b`` -> ``--a-b--``."""
    return f"--{cwd.strip('/').replace('/', '-')}--"


def _ts(value: object) -> datetime | None:
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _local_day(ts: datetime) -> date:
    return ts.astimezone().date()


def _is_prompt(message: dict[str, Any]) -> bool:
    """A user message with text (tool results have their own role)."""
    content = message.get("content")
    if isinstance(content, str):
        return bool(content.strip())
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "text" for b in content)


def _model(provider: object, model: object) -> str | None:
    if not isinstance(model, str) or not model:
        return None
    return f"{provider}/{model}"[:128] if isinstance(provider, str) and provider else model[:128]


def fold_line(raw: bytes, delta: SessionDelta) -> None:
    """Add what one transcript line says to ``delta`` (metadata and counters only)."""
    if not any(p in raw for p in _PREFILTER):
        return
    try:
        obj = json.loads(raw)
    except ValueError:
        return
    if not isinstance(obj, dict):
        return
    kind, ts = obj.get("type"), _ts(obj.get("timestamp"))
    if kind == "session":
        if isinstance(obj.get("cwd"), str):
            delta.project_dir = obj["cwd"]
        if ts:
            delta.see(ts)
        return
    if kind == "session_info":  # the name given with /name
        name = obj.get("name")
        delta.title = name.strip() if isinstance(name, str) and name.strip() else delta.title
        return
    if kind == "model_change":
        delta.model = _model(obj.get("provider"), obj.get("modelId")) or delta.model
        return
    message = obj.get("message")
    if kind != "message" or not isinstance(message, dict) or ts is None:
        return
    delta.see(ts)
    role = message.get("role")
    if role == "user" and _is_prompt(message):
        delta.usage_for(_local_day(ts)).turns += 1
        delta.set_status("running", ts)
    elif role == "assistant":
        delta.model = _model(message.get("provider"), message.get("model")) or delta.model
        stop = message.get("stopReason")
        status = "running" if stop in _RUNNING_STOPS else "error" if stop in _ERROR_STOPS else "idle"
        delta.set_status(status, ts)
        usage = message.get("usage")
        if isinstance(usage, dict):
            u = delta.usage_for(_local_day(ts))
            u.requests += 1
            u.tokens_in += int(usage.get("input") or 0)
            u.tokens_out += int(usage.get("output") or 0)
            u.cache_read += int(usage.get("cacheRead") or 0)
            u.cache_write += int(usage.get("cacheWrite") or 0)
            delta.context_tokens = sum(int(usage.get(k) or 0) for k in ("input", "cacheRead", "cacheWrite"))
            cost = usage.get("cost")
            if isinstance(cost, dict) and isinstance(cost.get("total"), int | float):
                u.cost += float(cost["total"])
    elif role == "toolResult":
        delta.set_status("running", ts)


def ingest_file(database: Database, path: Path, bus: MessageBus) -> bool:
    """Ingest new lines of one transcript, as one command. Returns True if more data is pending."""
    stat = path.stat()
    with database.session() as db:
        cur = views.get_cursor(db, SOURCE, str(path))
        moved = views.moved(db, CLI, session_id(path), str(path))
    offset = cur.offset
    restart = moved or stat.st_size < offset or rewritten(path, offset, cur.state or {})
    if restart:
        log.info("pi transcript moved, shrank or was rewritten, re-reading from start: %s", path)
        offset = 0
    raw, new_offset = read_complete_lines(path, offset, CHUNK_BYTES)
    lines = raw.splitlines()
    delta = SessionDelta(source_path=str(path))
    for line in lines:
        fold_line(line, delta)
    bus.handle(
        ApplySessionDelta(
            cli=CLI,
            external_id=session_id(path),
            source=SOURCE,
            key=str(path),
            delta=delta,
            offset=new_offset,
            size=stat.st_size,
            mtime=stat.st_mtime,
            state={"fingerprint": file_fingerprint(path, new_offset)},
            restart=restart,
            chunk=archive.pack(raw, offset),
        )
    )
    return new_offset < stat.st_size and bool(lines)


def transcript_paths(pi_dir: Path) -> list[Path]:
    """All session transcripts, oldest first."""
    sessions = pi_dir / "sessions"
    if not sessions.is_dir():
        return []
    return sorted(sessions.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime)


def scan(database: Database, pi_dir: Path, bus: MessageBus) -> int:
    """One pass over every transcript. Returns the number of files that changed."""
    changed = 0
    for path in transcript_paths(pi_dir):
        changed += _ingest_until_done(database, path, bus)
    return changed


def _is_current(database: Database, path: Path) -> bool:
    with database.session() as db:
        cur = views.get_cursor(db, SOURCE, str(path))
    stat = path.stat()
    return cur.is_current(stat.st_size, stat.st_mtime)


def _read_to_end(database: Database, path: Path, bus: MessageBus) -> None:
    while ingest_file(database, path, bus):
        pass


def _ingest_until_done(database: Database, path: Path, bus: MessageBus) -> int:
    """Read one transcript to its end. Returns 1 if it had changed, else 0 (also when unreadable)."""
    try:
        if _is_current(database, path):
            return 0
        _read_to_end(database, path, bus)
    except OSError as exc:
        log.warning("cannot read %s: %s", path, exc)
        return 0
    except Exception:  # the files after this one are still read
        log.exception("cannot ingest %s", path)
        return 0
    return 1


# ------------------------------------------------------------------------------------------------ live


def live_sessions(pi_dir: Path, processes: dict[int, str]) -> dict[str, Live]:
    """Per working directory, its N most recent transcripts are the sessions of its N ``pi`` processes."""
    live: dict[str, Live] = {}
    for cwd, pids in by_cwd(processes).items():
        folder = pi_dir / "sessions" / encode_cwd(cwd)
        if not folder.is_dir():
            continue
        recent = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[: len(pids)]
        for path, pid in zip(recent, pids, strict=False):
            live[session_id(path)] = Live(pid)
    return live


def scan_live(
    pi_dir: Path,
    bus: MessageBus,
    processes: dict[int, str] | None = None,
    terminals: Mapping[int, str] | None = None,
) -> int:
    """Mark pi sessions with a running process online, every other pi session offline. Returns changed rows."""
    found = running(CLI) if processes is None else processes
    return mark_live(bus, CLI, live_sessions(pi_dir, found), terminals)
