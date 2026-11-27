"""A session's conversation, read on demand from its CLI's own files for display, else from Charles' archive.

The CLI's files come first: they are the freshest, a line still being written included. Once they are gone (the
CLIs delete them after a while), the copy Charles archived is read instead (``archived``: a callable that loads it,
see ``charles.modules.sessions.service.archive``). Entries live only in a small in-process LRU of parsed transcripts
keyed by CLI and path. Each entry's text is capped. :func:`first_prompt` reads just the opening of a transcript, for
a session list that needs a name for untitled sessions.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC
from datetime import datetime
import hashlib
import io
from itertools import starmap
import json
import os
from pathlib import Path
import re
import sqlite3
from threading import Lock
from typing import TYPE_CHECKING
from typing import Any
from typing import BinaryIO
from typing import Literal

import zstandard

if TYPE_CHECKING:
    from collections.abc import Iterable
    from collections.abc import Iterator

Kind = Literal["user", "assistant", "thinking", "tool_call", "tool_result", "system"]

MAX_TEXT = 20_000
CACHE_SIZE = 4

type Archived = Callable[[], bytes | None]
"""Loads the bytes Charles archived of a session's source, or ``None`` when it archived none."""


@dataclass(frozen=True)
class Entry:
    """One displayable step of a conversation."""

    kind: Kind
    ts: datetime | None
    text: str
    tool: str | None = None
    is_error: bool = False
    truncated: bool = False


class UnavailableError(Exception):
    """The conversation cannot be read; ``reason`` says why in a few words."""

    def __init__(self, reason: str) -> None:
        """Keep the reason."""
        self.reason = reason
        super().__init__(reason)


def make_entry(kind: Kind, ts: datetime | None, text: str, tool: str | None = None, *, is_error: bool = False) -> Entry:
    """Build an entry, capping its text at :data:`MAX_TEXT` characters."""
    cut = len(text) > MAX_TEXT
    return Entry(kind, ts, text[:MAX_TEXT] if cut else text, tool, is_error=is_error, truncated=cut)


def compact(value: object) -> str:
    """Tool input as compact JSON."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, default=str)


def _iso(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _json(raw: bytes | str) -> dict[str, Any] | None:
    try:
        obj = json.loads(raw)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _blocks(content: object) -> list[dict[str, Any]]:
    """Content as a list of blocks: a plain string is one text block."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, list):
        return [b for b in content if isinstance(b, dict)]
    return []


def _joined_text(content: object) -> str:
    """The text blocks of a tool result, joined by newlines."""
    return "\n".join(str(b.get("text") or "") for b in _blocks(content) if b.get("type") == "text")


def _text(kind: Kind, ts: datetime | None, value: object) -> Entry | None:
    """A text-like entry, or ``None`` when empty."""
    return make_entry(kind, ts, value) if isinstance(value, str) and value.strip() else None


# ---------------------------------------------------------------------------------------------- claude


def _claude_block(role: Kind, ts: datetime | None, block: dict[str, Any], names: dict[str, str]) -> Entry | None:
    kind = block.get("type")
    if kind == "text":
        return _text(role, ts, block.get("text"))
    if kind == "thinking":
        return _text("thinking", ts, block.get("thinking"))
    if kind in {"tool_use", "server_tool_use"}:
        name = str(block.get("name") or "")
        names[str(block.get("id"))] = name
        return make_entry("tool_call", ts, compact(block.get("input")), name or None)
    if kind == "tool_result":
        text = _joined_text(block.get("content"))
        tool = names.get(str(block.get("tool_use_id")))
        return make_entry("tool_result", ts, text, tool, is_error=bool(block.get("is_error")))
    return None


class _ClaudeParser:
    """Claude block deduplication and tool names across batches of lines."""

    def __init__(self) -> None:
        self.seen: set[tuple[str, bytes]] = set()
        self.names: dict[str, str] = {}

    def clone(self) -> _ClaudeParser:
        other = _ClaudeParser()
        other.seen = self.seen.copy()
        other.names = self.names.copy()
        return other

    def feed(self, lines: Iterable[bytes]) -> list[Entry]:
        out: list[Entry] = []
        for raw in lines:
            obj = _json(raw)
            if (
                obj is None
                or obj.get("type") not in {"user", "assistant"}
                or obj.get("isSidechain")
                or obj.get("isMeta")
            ):
                continue
            message = obj.get("message")
            if not isinstance(message, dict):
                continue
            role: Kind = "user" if obj["type"] == "user" else "assistant"
            ts, mid = _iso(obj.get("timestamp")), message.get("id")
            for block in _blocks(message.get("content")):
                if isinstance(mid, str):
                    key = (mid, hashlib.blake2b(compact(block).encode(), digest_size=16).digest())
                    if key in self.seen:
                        continue
                    self.seen.add(key)
                entry = _claude_block(role, ts, block, self.names)
                if entry is not None:
                    out.append(entry)
        return out


def parse_claude(lines: Iterable[bytes]) -> list[Entry]:
    """Entries of a Claude Code transcript; sidechain, meta and repeated blocks are skipped."""
    return _ClaudeParser().feed(lines)


# -------------------------------------------------------------------------------------------------- pi

_PI_ROLES: dict[str, Kind] = {"user": "user", "assistant": "assistant", "system": "system"}


def _pi_block(role: Kind, ts: datetime | None, block: dict[str, Any], names: dict[str, str]) -> Entry | None:
    kind = block.get("type")
    if kind == "text":
        return _text(role, ts, block.get("text"))
    if kind == "thinking":
        return _text("thinking", ts, block.get("thinking"))
    if kind == "toolCall":
        name = str(block.get("name") or "")
        names[str(block.get("id"))] = name
        return make_entry("tool_call", ts, compact(block.get("arguments")), name or None)
    return None


class _PiParser:
    """Pi tool names across batches of lines."""

    def __init__(self) -> None:
        self.names: dict[str, str] = {}

    def clone(self) -> _PiParser:
        other = _PiParser()
        other.names = self.names.copy()
        return other

    def feed(self, lines: Iterable[bytes]) -> list[Entry]:
        out: list[Entry] = []
        for raw in lines:
            obj = _json(raw) or {}
            message = obj.get("message") if obj.get("type") == "message" else None
            if not isinstance(message, dict):
                continue
            ts, role = _iso(obj.get("timestamp")), message.get("role")
            if role == "toolResult":
                tool = message.get("toolName") or self.names.get(str(message.get("toolCallId")))
                text = _joined_text(message.get("content"))
                out.append(make_entry("tool_result", ts, text, tool, is_error=bool(message.get("isError"))))
                continue
            kind = _PI_ROLES.get(str(role))
            if kind is None:
                continue
            for block in _blocks(message.get("content")):
                entry = _pi_block(kind, ts, block, self.names)
                if entry is not None:
                    out.append(entry)
        return out


def parse_pi(lines: Iterable[bytes]) -> list[Entry]:
    """Entries of a pi transcript (its ``message`` lines)."""
    return _PiParser().feed(lines)


# ----------------------------------------------------------------------------------------------- codex

# What codex adds to a user message that the person did not type: its context, AGENTS.md and the like.
_CODEX_INJECTED = ("<environment_context>", "<user_instructions>", "# AGENTS.md instructions", "<turn_aborted>")


def _codex_output(value: object) -> str:
    """A tool's output: a string, or a list of text items (JSON when it is neither)."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(str(b.get("text") or "") for b in value if isinstance(b, dict) and "text" in b)
    content = value.get("content") if isinstance(value, dict) else None
    return content if isinstance(content, str) else compact(value)


def _codex_arguments(value: object) -> str:
    """A function call's arguments (a JSON string), as compact JSON; text that is not JSON as it is."""
    if isinstance(value, str):
        parsed = _json(value)
        return compact(parsed) if parsed is not None else value
    return compact(value)


class _CodexParser:
    """Codex tool names across batches of lines, to name each output after its call."""

    def __init__(self) -> None:
        self.names: dict[str, str] = {}

    def clone(self) -> _CodexParser:
        other = _CodexParser()
        other.names = self.names.copy()
        return other

    def _user(self, ts: datetime | None, item: dict[str, Any]) -> Entry | None:
        """What the person typed: ``item_completed`` of a ``UserMessage`` (``user_message`` in older rollouts)."""
        if item.get("type") == "user_message":
            return _text("user", ts, item.get("message"))
        content = item.get("content") if item.get("type") == "UserMessage" else None
        text = "\n".join(str(b.get("text") or "") for b in _blocks(content) if b.get("type") == "text")
        return None if text.lstrip().startswith(_CODEX_INJECTED) else _text("user", ts, text)

    def _item(self, ts: datetime | None, item: dict[str, Any]) -> Entry | None:
        kind = item.get("type")
        if kind == "message" and item.get("role") == "assistant":
            text = "".join(
                str(b.get("text") or "") for b in _blocks(item.get("content")) if b.get("type") == "output_text"
            )
            return _text("assistant", ts, text)
        if kind == "reasoning":
            summary = item.get("summary")
            parts = (
                [str(b.get("text") or "") for b in summary if isinstance(b, dict)] if isinstance(summary, list) else []
            )
            return _text("thinking", ts, "\n\n".join(p for p in parts if p))
        if kind in {"function_call", "custom_tool_call"}:
            name = str(item.get("name") or "")
            self.names[str(item.get("call_id"))] = name
            raw = item.get("arguments") if kind == "function_call" else item.get("input")
            text = _codex_arguments(raw) if kind == "function_call" else str(raw or "")
            return make_entry("tool_call", ts, text, name or None)
        if kind in {"function_call_output", "custom_tool_call_output"}:
            tool = self.names.get(str(item.get("call_id"))) or None
            return make_entry("tool_result", ts, _codex_output(item.get("output")), tool)
        if kind == "local_shell_call":
            action = item.get("action")
            return make_entry("tool_call", ts, compact(action), "shell")
        if kind == "web_search_call":
            return make_entry("tool_call", ts, compact(item.get("action")), "web_search")
        return None

    def feed(self, lines: Iterable[bytes]) -> list[Entry]:
        out: list[Entry] = []
        for raw in lines:
            obj = _json(raw) or {}
            payload = obj.get("payload")
            if not isinstance(payload, dict):
                continue
            ts, kind = _iso(obj.get("timestamp")), obj.get("type")
            entry: Entry | None = None
            if kind == "response_item":
                entry = self._item(ts, payload)
            elif (
                kind == "event_msg"
                and payload.get("type") == "item_completed"
                and isinstance(payload.get("item"), dict)
            ):
                entry = self._user(ts, payload["item"])
            elif kind == "event_msg" and payload.get("type") == "user_message":
                entry = self._user(ts, payload)
            if entry is not None:
                out.append(entry)
        return out


def parse_codex(lines: Iterable[bytes]) -> list[Entry]:
    """Entries of a codex rollout: what the person typed, the agent's answers, reasoning summaries and tools."""
    return _CodexParser().feed(lines)


# -------------------------------------------------------------------------------------------- opencode

_SESSION = "SELECT 1 FROM session WHERE id = ?"
_PARTS = """
SELECT m.data, p.data, p.time_created
FROM part p JOIN message m ON m.id = p.message_id
WHERE p.session_id = ?
ORDER BY m.time_created, m.id, p.time_created, p.id
"""


def _ms(value: object) -> datetime | None:
    return datetime.fromtimestamp(value / 1000, tz=UTC) if isinstance(value, int) else None


def _opencode_tool(ts: datetime | None, part: dict[str, Any]) -> Iterator[Entry]:
    """A tool part: its call, then its result once it finished.

    Yields:
        The call entry, then the result entry when the tool completed or failed.
    """
    name = str(part.get("tool") or "") or None
    state = part.get("state")
    state = state if isinstance(state, dict) else {}
    yield make_entry("tool_call", ts, compact(state.get("input")), name)
    status = state.get("status")
    if status == "completed":
        yield make_entry("tool_result", ts, str(state.get("output") or ""), name)
    elif status == "error":
        yield make_entry("tool_result", ts, str(state.get("error") or state.get("output") or ""), name, is_error=True)


def opencode_entries(rows: Iterable[tuple[str, str, object]]) -> list[Entry]:
    """Entries from ``(message data, part data, part time)`` rows; synthetic text parts are skipped."""
    out: list[Entry] = []
    for message_data, part_data, created in rows:
        message, part = _json(message_data) or {}, _json(part_data) or {}
        ts, kind = _ms(created), part.get("type")
        role: Kind = "user" if message.get("role") == "user" else "assistant"
        entry: Entry | None = None
        if kind == "text" and not part.get("synthetic"):
            entry = _text(role, ts, part.get("text"))
        elif kind == "reasoning":
            entry = _text("thinking", ts, part.get("text"))
        elif kind == "tool":
            out.extend(_opencode_tool(ts, part))
        if entry is not None:
            out.append(entry)
    return out


def read_opencode(db_path: Path, session_id: str) -> list[Entry]:
    """Entries of an opencode session, read from its database opened read-only.

    Not cached: opencode writes through a WAL, so the main file's mtime does not track changes.
    """
    if not db_path.is_file():
        raise UnavailableError("opencode database not found")
    try:
        with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)) as conn:
            if conn.execute(_SESSION, (session_id,)).fetchone() is None:
                raise UnavailableError("opencode session not found")
            rows = conn.execute(_PARTS, (session_id,)).fetchall()
    except sqlite3.Error as exc:
        raise UnavailableError("opencode database not readable") from exc
    return opencode_entries(rows)


SNAPSHOT_KEYS = ("role", "part", "time")
"""An archived opencode session is one JSON object per part with these keys: its message's role, the part's data
(as opencode stored it) and when the part was created."""


def opencode_snapshot_rows(data: bytes) -> list[tuple[str, str, object]]:
    """The ``(message data, part data, part time)`` rows of an archived opencode session (:func:`opencode_entries`)."""
    rows: list[tuple[str, str, object]] = []
    for line in io.BytesIO(data):
        row = _json(line)
        if row is not None and isinstance(row.get("part"), str):
            rows.append((json.dumps({"role": row.get("role")}), row["part"], row.get("time")))
    return rows


# ---------------------------------------------------------------------------------------------- entry


_Parser = _ClaudeParser | _PiParser | _CodexParser
_PARSERS: dict[str, type[_Parser]] = {"claude": _ClaudeParser, "pi": _PiParser, "codex": _CodexParser}
TRANSCRIPT_CLIS = frozenset(_PARSERS)


@dataclass
class _Snapshot:
    device: int
    inode: int
    mtime_ns: int
    size: int
    offset: int
    entries: tuple[Entry, ...]
    parser: _Parser
    prefix_digest: bytes
    visible: tuple[Entry, ...]


_cache_lock = Lock()


class _TranscriptCache(OrderedDict[tuple[str, str], _Snapshot]):
    def cache_clear(self) -> None:
        """Discard cached transcripts (also used by tests)."""
        with _cache_lock:
            self.clear()


_parsed = _TranscriptCache()


def _prefix_digest(fh: BinaryIO, offset: int) -> bytes:
    """Fingerprint the beginning and end of the committed prefix."""
    digest = hashlib.blake2b(digest_size=16)
    fh.seek(0)
    digest.update(fh.read(min(offset, 4096)))
    fh.seek(max(0, offset - 4096))
    digest.update(fh.read(min(offset, 4096)))
    return digest.digest()


def _load_snapshot(cli: str, path: str, previous: _Snapshot | None) -> _Snapshot:
    with Path(path).open("rb") as fh:
        info = os.fstat(fh.fileno())
        if previous is not None and (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size) == (
            previous.device,
            previous.inode,
            previous.mtime_ns,
            previous.size,
        ):
            return previous
        grows = (
            previous is not None
            and info.st_dev == previous.device
            and info.st_ino == previous.inode
            and info.st_size > previous.size
            and info.st_size > previous.offset
            and _prefix_digest(fh, previous.offset) == previous.prefix_digest
        )
        offset = previous.offset if grows and previous is not None else 0
        parser = previous.parser.clone() if grows and previous is not None else _PARSERS[cli]()
        fh.seek(offset)
        data = fh.read(info.st_size - offset)
        complete = data.rfind(b"\n") + 1
        committed_offset = offset + complete
        fingerprint = _prefix_digest(fh, committed_offset)
    entries = parser.feed(line + b"\n" for line in data[:complete].split(b"\n")[:-1])
    result = (previous.entries if grows and previous is not None else ()) + tuple(entries)
    # A valid final JSON object is displayable, but its parser state and bytes are
    # not committed until a newline arrives (or the line is rewritten).
    visible = result
    if complete < len(data) and _json(data[complete:]) is not None:
        visible += tuple(parser.clone().feed([data[complete:]]))
    return _Snapshot(
        info.st_dev,
        info.st_ino,
        info.st_mtime_ns,
        info.st_size,
        committed_offset,
        result,
        parser,
        fingerprint,
        visible,
    )


def _load_compressed(cli: str, path: str, previous: _Snapshot | None) -> _Snapshot:
    """A compressed rollout (codex, once a session is done): it no longer grows, so it is read whole on change."""
    info = Path(path).stat()
    if previous is not None and (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size) == (
        previous.device,
        previous.inode,
        previous.mtime_ns,
        previous.size,
    ):
        return previous
    try:
        data = zstandard.ZstdDecompressor().decompressobj().decompress(Path(path).read_bytes())
    except zstandard.ZstdError as exc:
        raise OSError(str(exc)) from exc
    parser = _PARSERS[cli]()
    entries = tuple(parser.feed(data.splitlines()))
    return _Snapshot(
        info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size, info.st_size, entries, parser, b"", entries
    )


def _read_transcript(cli: str, source_path: str | None) -> tuple[Entry, ...]:
    if not source_path:
        raise UnavailableError("no transcript recorded")
    load = _load_compressed if source_path.endswith(".zst") else _load_snapshot
    key = (cli, source_path)
    while True:
        with _cache_lock:
            previous = _parsed.get(key)
        try:
            snapshot = load(cli, source_path, previous)
        except FileNotFoundError as exc:
            raise UnavailableError("transcript not found") from exc
        except OSError as exc:
            raise UnavailableError("transcript not readable") from exc
        with _cache_lock:
            if _parsed.get(key) is not previous:
                continue
            _parsed[key] = snapshot
            _parsed.move_to_end(key)
            if len(_parsed) > CACHE_SIZE:
                _parsed.popitem(last=False)
            return snapshot.visible


def from_archive(cli: str, data: bytes) -> list[Entry]:
    """The conversation in what Charles archived of a session's source.

    Raises:
        UnavailableError: The CLI is unsupported.
    """
    if cli in TRANSCRIPT_CLIS:
        return _PARSERS[cli]().feed(io.BytesIO(data))  # lines split on ``\n`` only, as the CLI wrote them
    if cli == "opencode":
        return opencode_entries(opencode_snapshot_rows(data))
    raise UnavailableError(f"conversation not supported for {cli}")


def _or_archived(cli: str, error: UnavailableError, archived: Archived | None) -> list[Entry]:
    """The archived conversation when the source is gone, else ``error`` again."""
    data = None if archived is None else archived()
    if data is None:
        raise error
    return from_archive(cli, data)


def read(
    cli: str, source_path: str | None, external_id: str, opencode_db: Path, archived: Archived | None = None
) -> tuple[Entry, ...]:
    """The full conversation of a session, oldest first: from its source, else from what ``archived`` loads.

    Raises:
        UnavailableError: The CLI is unsupported, or its source is missing or unreadable and nothing is archived.
    """
    try:
        if cli in TRANSCRIPT_CLIS:
            return _read_transcript(cli, source_path)
        if cli == "opencode":
            return tuple(read_opencode(opencode_db, external_id))
    except UnavailableError as exc:
        return tuple(_or_archived(cli, exc, archived))
    raise UnavailableError(f"conversation not supported for {cli}")


# ---------------------------------------------------------------------------------------- first prompt

FIRST_PROMPT_MAX = 120
"""Characters kept of the first prompt: a list cell, not the message."""
FIRST_PROMPT_SCAN = 2 * 1024 * 1024
"""Bytes read at most looking for it: a transcript that opens with megabytes of other lines has none to show."""
FIRST_PROMPT_CACHE = 512
# What the CLI writes as a user message but the person did not type: slash commands, their output, reminders,
# a background task's end, a shell command run with ``!`` and its output, the summary of an earlier conversation.
_NOT_TYPED = (
    "<command-name>",
    "<command-message>",
    "<command-args>",
    "<local-command",
    "<system-reminder>",
    "Caveat:",
    "<task-notification>",
    "<bash-input>",
    "<bash-stdout>",
    "<bash-stderr>",
    "This session is being continued from a previous conversation",
)
# Reminders the CLI adds inside a message, and the tags around a paste (the paste itself is what was typed).
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)
_PASTE_TAG = re.compile(r"</?pasted_content(?:\s[^>]*)?>")

_FIRST_USER_PARTS = """
SELECT p.data
FROM part p JOIN message m ON m.id = p.message_id
WHERE p.session_id = ?
  -- CASE, not AND: it guarantees json_extract never sees a malformed row, which would fail the whole query.
  AND CASE WHEN json_valid(m.data) THEN json_extract(m.data, '$.role') END = 'user'
ORDER BY m.time_created, m.id, p.time_created, p.id
LIMIT 20
"""


@dataclass(frozen=True)
class _FirstPrompt:
    """What a scan of one transcript found, and the file it scanned (to rescan only once it changes)."""

    text: str | None
    size: int
    mtime_ns: int


_first_lock = Lock()
_first_prompts: OrderedDict[tuple[str, str], _FirstPrompt] = OrderedDict()


def as_prompt(text: str) -> str | None:
    """A typed prompt on one line, capped; ``None`` for what the person did not type."""
    stripped = _PASTE_TAG.sub("", _REMINDER.sub("", text)).strip()
    if not stripped or stripped.startswith(_NOT_TYPED):
        return None
    line = " ".join(stripped.split())
    return line if len(line) <= FIRST_PROMPT_MAX else line[: FIRST_PROMPT_MAX - 1].rstrip() + "…"


def _lines(path: str) -> Iterator[bytes]:
    """A transcript's lines, decompressed as they are read when it is a ``.zst``.

    Yields:
        Each line, with its line break.
    """
    with Path(path).open("rb") as fh:
        if path.endswith(".zst"):
            with zstandard.ZstdDecompressor().stream_reader(fh) as reader:
                yield from io.BufferedReader(reader)
        else:
            yield from fh


def _parse_file(cli: str, source_path: str | None) -> list[Entry]:
    if not source_path:
        raise UnavailableError("no transcript recorded")
    try:
        return _PARSERS[cli]().feed(_lines(source_path))
    except FileNotFoundError as exc:
        raise UnavailableError("transcript not found") from exc
    except (OSError, zstandard.ZstdError) as exc:
        raise UnavailableError("transcript not readable") from exc


def read_uncached(
    cli: str, source_path: str | None, external_id: str, opencode_db: Path, archived: Archived | None = None
) -> list[Entry]:
    """The full conversation of a session like :func:`read`, parsed now and kept out of its cache.

    For reads across many sessions at once, which would otherwise evict the few conversations open in the console.

    Raises:
        UnavailableError: The CLI is unsupported, or its source is missing or unreadable and nothing is archived.
    """
    if cli not in TRANSCRIPT_CLIS and cli != "opencode":
        raise UnavailableError(f"conversation not supported for {cli}")
    try:
        return read_opencode(opencode_db, external_id) if cli == "opencode" else _parse_file(cli, source_path)
    except UnavailableError as exc:
        return _or_archived(cli, exc, archived)


def _scan_transcript(cli: str, path: str) -> str | None:
    """The first typed prompt of a claude, pi or codex transcript, reading lines only until it."""
    return _scan_lines(cli, _lines(path))


def _scan_lines(cli: str, lines: Iterable[bytes]) -> str | None:
    parser = _PARSERS[cli]()
    read = 0
    for raw in lines:
        read += len(raw)
        if read > FIRST_PROMPT_SCAN:
            return None
        for entry in parser.feed([raw]):
            prompt = as_prompt(entry.text) if entry.kind == "user" else None
            if prompt:
                return prompt
    return None


def _first_in_transcript(cli: str, path: str) -> str | None:
    info = Path(path).stat()
    key = (cli, path)
    with _first_lock:
        known = _first_prompts.get(key)
    # Once found, the first prompt never changes; until then, rescan only a file that changed.
    if known is not None and (
        known.text is not None or (known.size, known.mtime_ns) == (info.st_size, info.st_mtime_ns)
    ):
        return known.text
    found = _FirstPrompt(_scan_transcript(cli, path), info.st_size, info.st_mtime_ns)
    with _first_lock:
        _first_prompts[key] = found
        _first_prompts.move_to_end(key)
        if len(_first_prompts) > FIRST_PROMPT_CACHE:
            _first_prompts.popitem(last=False)
    return found.text


def _first_in_opencode(db_path: Path, session_id: str, head: Archived | None = None) -> str | None:
    """Not cached, like :func:`read_opencode`: one indexed query over the session's first user parts.

    A session opencode no longer has (or no opencode database) is looked for in the archive.
    """
    if not db_path.is_file():
        return _first_in_archive("opencode", head)
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)) as conn:
        if conn.execute(_SESSION, (session_id,)).fetchone() is None:
            return _first_in_archive("opencode", head)
        rows = conn.execute(_FIRST_USER_PARTS, (session_id,)).fetchall()
    return next(filter(None, starmap(_typed_part, rows)), None)


def _first_in_archive(cli: str, head: Archived | None) -> str | None:
    """The first typed prompt in the opening bytes of an archived source (``head`` loads at most a scan's worth)."""
    data = None if head is None else head()
    if not data:
        return None
    if cli == "opencode":
        return next(filter(None, (_typed_part(part) for _, part, _ in opencode_snapshot_rows(data))), None)
    return _scan_lines(cli, io.BytesIO(data[:FIRST_PROMPT_SCAN]))


def _typed_part(data: str) -> str | None:
    """A text part the person typed (not one opencode added), as a prompt."""
    part = _json(data) or {}
    if part.get("type") == "text" and not part.get("synthetic") and isinstance(part.get("text"), str):
        return as_prompt(part["text"])
    return None


def first_prompt(
    cli: str, source_path: str | None, external_id: str, opencode_db: Path, head: Archived | None = None
) -> str | None:
    """The first prompt the person typed in a session, on one line and capped: a name for an untitled session.

    Read now from the CLI's own source, else from the opening of what Charles archived (``head``). Never raises:
    a session whose source is missing, unreadable or not supported, and not archived, simply has none.
    """
    try:
        if cli in TRANSCRIPT_CLIS:
            if source_path and Path(source_path).exists():
                return _first_in_transcript(cli, source_path)
            return _first_in_archive(cli, head)
        if cli == "opencode":
            return _first_in_opencode(opencode_db, external_id, head)
    except (OSError, sqlite3.Error, zstandard.ZstdError):
        return None
    return None


def first_prompts_clear() -> None:
    """Discard remembered first prompts (used by tests)."""
    with _first_lock:
        _first_prompts.clear()
