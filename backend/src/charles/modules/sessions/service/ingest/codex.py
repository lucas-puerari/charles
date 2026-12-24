"""Codex sessions: usage and history from its rollouts, online state from its running processes.

Codex writes one rollout per session, ``$CODEX_HOME/sessions/YYYY/MM/DD/rollout-<time>-<session id>.jsonl``, and may
later compress it (``.jsonl.zst``) or move it to ``archived_sessions``. Its first line is ``session_meta`` (cwd, and
which client or parent agent started it); ``turn_context`` lines name the model, ``event_msg`` lines mark a turn's
start and end and report each request's tokens (``token_count``). Only metadata and counters are read.

The cursor is keyed by session id and counts bytes of the uncompressed rollout, so a rollout that is compressed or
archived carries on from where it was read. Sessions a parent agent spawned (Codex's own reviewers and sub-agents)
are left out, as Claude Code's sidechains are.

Codex keeps no registry of running sessions: a session is online while an interactive ``codex`` process runs in its
working directory and it is the most recent session there. Codex' own servers (``codex app-server``, which the TUI
may start and leave running in its folder) are not sessions.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from datetime import datetime
from functools import lru_cache
import json
import logging
from pathlib import Path
import re
from typing import Any

import zstandard

from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.integrations.agent_cli.context import Price
from charles.integrations.agent_cli.context import lookup
from charles.modules.sessions import views
from charles.modules.sessions.domain.commands import ApplySessionDelta
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest.claude_code import FINGERPRINT_BYTES
from charles.modules.sessions.service.ingest.claude_code import file_fingerprint
from charles.modules.sessions.service.ingest.claude_code import fingerprint
from charles.modules.sessions.service.ingest.processes import Live
from charles.modules.sessions.service.ingest.processes import by_cwd
from charles.modules.sessions.service.ingest.processes import mark_live
from charles.modules.sessions.service.ingest.processes import run
from charles.modules.sessions.service.ingest.processes import running

log = logging.getLogger(__name__)

CLI = "codex"
SOURCE = "codex"
CHUNK_BYTES = 32 * 1024 * 1024
# How many of the most recent rollouts the live scan looks at for a running process's session.
LIVE_CANDIDATES = 200
_ROLLOUT = re.compile(r"rollout-.*-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl(?:\.zst)?")
# What the ingest reads: every other line (the conversation itself) is skipped before parsing.
_PREFILTER = (b'"session_meta"', b'"turn_context"', b'"event_msg"')
_HEAD = 160
_IDLE = {"task_complete", "turn_aborted"}
_WAITING = {"exec_approval_request", "apply_patch_approval_request"}
# ``codex <server>``: processes of Codex itself, not interactive sessions.
_SERVER = re.compile(r"(?:^|/)codex\s+(?:app-server|exec-server|remote-control|mcp-server)\b")
_TOKENS = ("input_tokens", "cached_input_tokens", "output_tokens")
# The tool codex asks the user with (its options in the TUI); waiting until its output.
_QUESTION = b'"request_user_input"'
# ``codex exec``: a session run without its TUI, as ``claude -p`` is.
HEADLESS_SOURCE = "exec"


@dataclass(frozen=True)
class Meta:
    """What a rollout's first line says: the session's folder, and whether an agent (not a person) started it."""

    cwd: str | None
    spawned: bool


def session_id(path: Path) -> str | None:
    """``rollout-2026-11-27T11-50-07-<uuid>.jsonl[.zst]`` -> ``<uuid>``; ``None`` for any other file."""
    match = _ROLLOUT.fullmatch(path.name)
    return match.group(1) if match else None


def read_bytes(path: Path) -> bytes:
    """A compressed rollout's text (a truncated frame keeps what it decompressed)."""
    raw = path.read_bytes()
    reader = zstandard.ZstdDecompressor().decompressobj()
    try:
        return reader.decompress(raw)
    except zstandard.ZstdError as exc:
        raise OSError(f"not a zstd file: {exc}") from exc


def _first_line(path: Path) -> bytes:
    if path.suffix != ".zst":
        with path.open("rb") as fh:
            return fh.readline()
    with path.open("rb") as fh, zstandard.ZstdDecompressor().stream_reader(fh) as reader:
        head = b""
        while b"\n" not in head:
            chunk = reader.read(64 * 1024)
            if not chunk:
                break
            head += chunk
        return head.partition(b"\n")[0]


@lru_cache(maxsize=4096)
def _read_meta(path: Path) -> Meta:
    """Raises ``ValueError`` (not cached) while the first line is unreadable or not yet whole."""
    try:
        obj = json.loads(_first_line(path))
    except (OSError, zstandard.ZstdError) as exc:
        raise ValueError(str(exc)) from exc
    payload = obj.get("payload") if isinstance(obj, dict) and obj.get("type") == "session_meta" else None
    if not isinstance(payload, dict):
        return Meta(cwd=None, spawned=False)
    source, cwd = payload.get("source"), payload.get("cwd")
    return Meta(cwd=cwd if isinstance(cwd, str) else None, spawned=isinstance(source, dict) and "subagent" in source)


def meta(path: Path) -> Meta:
    """The session's folder and origin, from the first line (it never changes, so it is read once per file)."""
    try:
        return _read_meta(path)
    except ValueError:
        return Meta(cwd=None, spawned=False)


def _ts(value: object) -> datetime | None:
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _local_day(ts: datetime) -> date:
    return ts.astimezone().date()


def _count(usage: dict[str, Any], key: str) -> int:
    value = usage.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _tokens(
    delta: SessionDelta, ts: datetime, info: object, state: dict[str, Any], prices: Mapping[str, Price]
) -> None:
    """Book one request's tokens; a report that repeats the session's running total is the same request again.

    Codex's ``input_tokens`` includes the cached part: what was not cached is booked as input, the rest as cache.
    Its cost is the session's model's price (codex records no cost), when a catalog knows it.
    """
    if not isinstance(info, dict):
        return  # a rate-limit update, no request
    total, last = info.get("total_token_usage"), info.get("last_token_usage")
    if not isinstance(total, dict) or not isinstance(last, dict):
        return
    seen = [_count(total, k) for k in _TOKENS]
    if seen == state.get("total"):
        return
    state["total"] = seen
    sent, cached = _count(last, "input_tokens"), _count(last, "cached_input_tokens")
    u = delta.usage_for(_local_day(ts))
    u.requests += 1
    u.tokens_in += max(sent - cached, 0)
    u.cache_read += cached
    u.tokens_out += _count(last, "output_tokens")
    delta.context_tokens = sent
    price = lookup(state.get("model"), prices)
    if price is not None:
        u.cost += price.cost(max(sent - cached, 0), _count(last, "output_tokens"), cached)


def _question(delta: SessionDelta, ts: datetime, item: dict[str, Any], state: dict[str, Any]) -> None:
    """A question to the user (``request_user_input``) waits for its answer: its output, with the same call id."""
    call = item.get("call_id")
    if item.get("type") == "function_call" and item.get("name") == "request_user_input" and isinstance(call, str):
        state["asking"] = call
        delta.set_status("waiting", ts)
    elif item.get("type") == "function_call_output" and call == state.get("asking"):
        state.pop("asking")
        delta.set_status("running", ts)


def fold_line(
    raw: bytes, delta: SessionDelta, state: dict[str, Any], prices: Mapping[str, Price] | None = None
) -> None:
    """Add what one rollout line says to ``delta`` (metadata and counters only); ``state`` carries across passes.

    ``prices``: by model, from the CLIs' catalogs (``context.prices``).
    """
    asking = state.get("asking")
    question = _QUESTION in raw or (isinstance(asking, str) and asking.encode() in raw)
    if not question and not any(p in raw[:_HEAD] for p in _PREFILTER):
        return
    try:
        obj = json.loads(raw)
    except ValueError:
        return
    payload = obj.get("payload") if isinstance(obj, dict) else None
    ts = _ts(obj.get("timestamp")) if isinstance(obj, dict) else None
    if not isinstance(payload, dict) or ts is None:
        return
    kind = obj.get("type")
    delta.see(ts)
    if kind == "session_meta":
        if isinstance(payload.get("cwd"), str):
            delta.project_dir = payload["cwd"]
        delta.headless = payload.get("source") == HEADLESS_SOURCE
        return
    if kind == "turn_context":
        model = payload.get("model")
        if isinstance(model, str) and model:
            delta.model = state["model"] = model[:128]
        return
    event = payload.get("type")
    if kind == "response_item":
        _question(delta, ts, payload, state)
        return
    if event == "task_started":
        delta.usage_for(_local_day(ts)).turns += 1
        delta.set_status("running", ts)
    elif event in _IDLE:
        delta.set_status("idle", ts)
    elif event in _WAITING:
        delta.set_status("waiting", ts)
    elif event == "error":
        delta.set_status("error", ts)
    elif event == "token_count":
        _tokens(delta, ts, payload.get("info"), state, prices or {})


def _complete_lines(data: bytes, offset: int) -> tuple[bytes, int]:
    """The whole lines of ``data`` after ``offset``, as they are (a line being written waits), and the new offset."""
    end = data.rfind(b"\n", offset) + 1
    if end <= offset:
        return b"", offset
    return data[offset:end], end


def _read_from(path: Path, offset: int) -> tuple[bytes, int, int]:
    """New whole lines from ``offset`` of the uncompressed rollout, as they are, the new offset and its length."""
    if path.suffix == ".zst":
        data = read_bytes(path)
        raw, end = _complete_lines(data, offset) if offset <= len(data) else (b"", offset)
        return raw, end, len(data)
    size = path.stat().st_size
    if offset > size:
        return b"", offset, size
    with path.open("rb") as fh:
        fh.seek(offset)
        data = fh.read(CHUNK_BYTES)
    end = data.rfind(b"\n") + 1
    if end == 0 and len(data) == CHUNK_BYTES:  # one line longer than a chunk: read it whole
        with path.open("rb") as fh:
            fh.seek(offset)
            data = fh.read()
        end = data.rfind(b"\n") + 1
    return data[:end], offset + end, size


def _fingerprint(path: Path, offset: int) -> str:
    """The rollout's fingerprint up to ``offset`` of its uncompressed bytes (the same once codex compresses it)."""
    if path.suffix != ".zst":
        return file_fingerprint(path, offset)
    data, size = read_bytes(path), min(offset, FINGERPRINT_BYTES)
    return fingerprint(data[:size], data[offset - size : offset])


def ingest_file(  # ruff: ignore[too-many-parameters]
    database: Database,
    path: Path,
    sid: str,
    bus: MessageBus,
    prices: Mapping[str, Price] | None = None,
    titles: Mapping[str, str] | None = None,
) -> bool:
    """Ingest new lines of one rollout, as one command. Returns True if more data is pending.

    ``titles``: the names codex gave its sessions (:func:`titles`).
    """
    stat = path.stat()
    with database.session() as db:
        cur = views.get_cursor(db, SOURCE, sid)
    offset, state = cur.offset, dict(cur.state or {})
    raw, new_offset, length = _read_from(path, offset)
    known = state.get("fingerprint")
    restart = length < offset or (offset > 0 and known is not None and known != _fingerprint(path, offset))
    if restart:
        log.info("codex rollout shrank or was rewritten, re-reading from start: %s", path)
        state, offset = {}, 0
        raw, new_offset, length = _read_from(path, 0)
    lines = raw.splitlines()
    delta = SessionDelta(source_path=str(path), title=(titles or {}).get(sid))
    for line in lines:
        fold_line(line, delta, state, prices)
    state["fingerprint"] = _fingerprint(path, new_offset)
    bus.handle(
        ApplySessionDelta(
            cli=CLI,
            external_id=sid,
            source=SOURCE,
            key=sid,
            delta=delta,
            offset=new_offset,
            size=stat.st_size,
            mtime=stat.st_mtime,
            state=state,
            restart=restart,
            chunk=archive.pack(raw, offset),
        )
    )
    return new_offset < length and bool(lines)


def rollouts(codex_dir: Path) -> dict[str, Path]:
    """Each session's rollout, by session id: its most recently written file, whether compressed or archived."""
    found: dict[str, tuple[float, Path]] = {}
    paths = [*(codex_dir / "sessions").glob("*/*/*/rollout-*"), *(codex_dir / "archived_sessions").glob("rollout-*")]
    for path in paths:
        sid = session_id(path)
        if sid is None:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if sid not in found or mtime > found[sid][0]:
            found[sid] = (mtime, path)
    return {sid: path for sid, (_, path) in sorted(found.items(), key=lambda item: item[1][0])}


def titles(codex_dir: Path) -> dict[str, str]:
    """The name codex gave each session (``session_index.jsonl``: one ``{id, thread_name}`` per line, latest last)."""
    try:
        raw = (codex_dir / "session_index.jsonl").read_bytes()
    except OSError:
        return {}
    found: dict[str, str] = {}
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        name = entry.get("thread_name") if isinstance(entry, dict) else None
        if isinstance(name, str) and name.strip() and isinstance(entry.get("id"), str):
            found[entry["id"]] = name.strip()
    return found


def scan(database: Database, codex_dir: Path, bus: MessageBus, prices: Mapping[str, Price] | None = None) -> int:
    """One pass over every rollout a person started (``prices``: see :func:`fold_line`). Returns sessions changed."""
    changed, names = 0, titles(codex_dir)
    for sid, path in rollouts(codex_dir).items():
        if not meta(path).spawned:
            changed += _ingest_until_done(database, path, sid, bus, (prices, names))
    return changed


def _ingest_until_done(
    database: Database,
    path: Path,
    sid: str,
    bus: MessageBus,
    known: tuple[Mapping[str, Price] | None, Mapping[str, str]] = (None, {}),
) -> int:
    """Read one rollout to its end (``known``: prices and titles). Returns 1 if it had changed, else 0."""
    try:
        stat = path.stat()
        with database.session() as db:
            if views.get_cursor(db, SOURCE, sid).is_current(stat.st_size, stat.st_mtime):
                return 0
        while ingest_file(database, path, sid, bus, *known):
            pass
    except OSError as exc:
        log.warning("cannot read %s: %s", path, exc)
        return 0
    except Exception:  # the files after this one are still read
        log.exception("cannot ingest %s", path)
        return 0
    return 1


# ------------------------------------------------------------------------------------------------ live


def sessions_only(processes: dict[int, str]) -> dict[int, str]:
    """The ``codex`` processes that are sessions: Codex' own servers left out."""
    if not processes:
        return {}
    pids = ",".join(str(pid) for pid in processes)
    servers = set()
    for line in run(["/bin/ps", "-o", "pid=,args=", "-p", pids]).splitlines():
        raw_pid, _, args = line.strip().partition(" ")
        if raw_pid.isdigit() and _SERVER.search(args.strip()):
            servers.add(int(raw_pid))
    return {pid: cwd for pid, cwd in processes.items() if pid not in servers}


def live_sessions(codex_dir: Path, processes: dict[int, str]) -> dict[str, Live]:
    """Per working directory, its N most recent sessions (of the latest rollouts) are those of its N processes."""
    groups = by_cwd(processes)
    if not groups:
        return {}
    recent = sorted(
        (p for p in (codex_dir / "sessions").glob("*/*/*/rollout-*.jsonl") if session_id(p)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:LIVE_CANDIDATES]
    by_folder: dict[str, list[str]] = {}
    for path in recent:
        info = meta(path)
        if info.cwd is not None and info.cwd in groups and not info.spawned:
            by_folder.setdefault(info.cwd, []).append(str(session_id(path)))
    live: dict[str, Live] = {}
    for cwd, sids in by_folder.items():
        for sid, pid in zip(sids, groups[cwd], strict=False):
            live[sid] = Live(pid)
    return live


def scan_live(
    codex_dir: Path,
    bus: MessageBus,
    processes: dict[int, str] | None = None,
    terminals: Mapping[int, str] | None = None,
) -> int:
    """Mark Codex sessions with a running process online, every other one offline. Returns changed rows."""
    found = sessions_only(running(CLI)) if processes is None else processes
    return mark_live(bus, CLI, live_sessions(codex_dir, found), terminals)
