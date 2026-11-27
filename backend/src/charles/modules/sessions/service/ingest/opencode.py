"""Read-only ingest of opencode sessions from its SQLite database.

opencode keeps per-session token and cost totals. Each pass reads sessions
updated since the last pass and books the increase on the day of the update.
The database is opened with ``mode=ro`` and never copied.

Each session is also archived (:func:`archive_quiet`): opencode changes a session's parts in place (a tool's result
lands in its call), so a session is archived whole, as a snapshot, once it has been quiet for :data:`QUIET_MS`.

opencode keeps no registry of running sessions: a session is online while an ``opencode`` process runs
in its directory and it is the most recently updated session there. A question still without its answer is your
turn (waiting); otherwise its status comes from its last
message (a prompt or an unfinished answer: working; a finished answer: your turn).
"""

from collections.abc import Mapping
from datetime import UTC
from datetime import datetime
from datetime import timedelta
import json
import logging
from pathlib import Path
import sqlite3
import time

from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.modules.sessions import views
from charles.modules.sessions.domain.commands import ApplySessionTotals
from charles.modules.sessions.domain.commands import ArchiveSnapshot
from charles.modules.sessions.domain.model import SessionTotals
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest.processes import Live
from charles.modules.sessions.service.ingest.processes import by_cwd
from charles.modules.sessions.service.ingest.processes import mark_live
from charles.modules.sessions.service.ingest.processes import running

log = logging.getLogger(__name__)

CLI = "opencode"
SOURCE = "opencode"
BATCH = 500

_QUERY = """
SELECT id, directory, title, model, time_created, time_updated, cost,
       tokens_input, tokens_output, tokens_cache_read, tokens_cache_write,
       (SELECT coalesce(json_extract(m.data, '$.tokens.input'), 0)
             + coalesce(json_extract(m.data, '$.tokens.cache.read'), 0)
             + coalesce(json_extract(m.data, '$.tokens.cache.write'), 0)
        FROM message m
        WHERE m.session_id = session.id AND json_extract(m.data, '$.role') = 'assistant'
          AND json_extract(m.data, '$.tokens.input') > 0
        ORDER BY m.time_created DESC LIMIT 1) AS context_tokens
FROM session
WHERE time_updated > ?
ORDER BY time_updated
LIMIT ?
"""


def _model_name(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        obj = json.loads(raw)
    except ValueError:
        return raw[:128]
    if isinstance(obj, dict) and obj.get("id"):
        provider = obj.get("providerID")
        return f"{provider}/{obj['id']}" if provider else str(obj["id"])
    return None


def _ms(value: int) -> datetime:
    return datetime.fromtimestamp(value / 1000, tz=UTC)


def fetch_updated(db_path: Path, since_ms: int, limit: int = BATCH) -> list[sqlite3.Row]:
    """Sessions updated after ``since_ms``, oldest update first."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        conn.row_factory = sqlite3.Row
        return list(conn.execute(_QUERY, (since_ms, limit)))
    finally:
        conn.close()


def _totals(row: sqlite3.Row) -> SessionTotals:
    """A session row of opencode's database: its metadata and its totals so far."""
    return SessionTotals(
        external_id=row["id"],
        project_dir=row["directory"],
        title=row["title"],
        model=_model_name(row["model"]),
        started_at=_ms(row["time_created"]),
        updated_at=_ms(row["time_updated"]),
        tokens_in=row["tokens_input"] or 0,
        tokens_out=row["tokens_output"] or 0,
        cache_read=row["tokens_cache_read"] or 0,
        cache_write=row["tokens_cache_write"] or 0,
        cost=row["cost"] or 0.0,
        context_tokens=row["context_tokens"],
    )


# A session archived once it went this long without a change (measured: 99% of the pauses between two writes of a
# working session are under 100 s), at most this many per pass.
QUIET_MS = 120_000
ARCHIVE_BATCH = 20

_QUIET = "SELECT id, time_updated FROM session WHERE time_updated < ? ORDER BY time_updated DESC"
# Each part with its message's role, in the order the conversation reads them (as ``conversation._PARTS``).
_SNAPSHOT = """
SELECT CASE WHEN json_valid(m.data) THEN json_extract(m.data, '$.role') END, p.data, p.time_created
FROM part p JOIN message m ON m.id = p.message_id
WHERE p.session_id = ?
ORDER BY m.time_created, m.id, p.time_created, p.id
"""


def snapshot(conn: sqlite3.Connection, session_id: str) -> bytes:
    """A session as Charles archives it: one JSON line per part (``conversation.SNAPSHOT_KEYS``)."""
    rows = conn.execute(_SNAPSHOT, (session_id,))
    return b"".join(
        json.dumps({"role": role, "part": part, "time": time}, ensure_ascii=False).encode() + b"\n"
        for role, part, time in rows
    )


def archive_quiet(database: Database, db_path: Path, bus: MessageBus, now_ms: int, retention_days: int = 0) -> int:
    """Archive the quiet sessions that changed since they were last archived, newest first, a batch per pass.

    Not those the retention drops (``retention_days``, 0: none): they would be archived and dropped on every pass.
    Returns how many were archived.
    """
    with database.session() as db:
        known = views.archived_versions(db, CLI)
        expired = (
            views.expired_sessions(
                db, CLI, datetime.fromtimestamp(now_ms / 1000, tz=UTC) - timedelta(days=retention_days)
            )
            if retention_days > 0
            else set()
        )
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        changed = [
            (sid, updated)
            for sid, updated in conn.execute(_QUIET, (now_ms - QUIET_MS,))
            if updated > known.get(sid, -1) and sid not in expired
        ][:ARCHIVE_BATCH]
        for sid, updated in changed:
            chunk = archive.pack(snapshot(conn, sid), 0)
            bus.handle(ArchiveSnapshot(cli=CLI, external_id=sid, version=updated, chunk=chunk))
    finally:
        conn.close()
    return len(changed)


def scan(database: Database, db_path: Path, bus: MessageBus, now_ms: int | None = None, retention_days: int = 0) -> int:
    """Ingest sessions changed since the last pass, one command per batch, then archive the quiet ones.

    ``retention_days``: see :func:`archive_quiet`. Returns how many were updated.
    """
    if not db_path.is_file():
        return 0
    try:
        now_ms = int(time.time() * 1000) if now_ms is None else now_ms
        archive_quiet(database, db_path, bus, now_ms, retention_days)
    except sqlite3.Error as exc:
        log.warning("opencode db not readable (%s): %s", db_path, exc)
    total = 0
    while True:
        with database.session() as db:
            since = int(views.get_cursor(db, SOURCE, str(db_path)).state.get("last_updated_ms", 0))
        try:
            rows = fetch_updated(db_path, since)
        except sqlite3.Error as exc:
            log.warning("opencode db not readable (%s): %s", db_path, exc)
            return total
        if not rows:
            return total
        # While a session's process runs, the live scan owns its status (see ``AgentSession.delta_to``).
        updated: int = bus.handle(
            ApplySessionTotals(
                cli=CLI,
                source=SOURCE,
                key=str(db_path),
                sessions=tuple(_totals(r) for r in rows),
                last_updated_ms=rows[-1]["time_updated"],
            )
        )
        total += updated
        if len(rows) < BATCH:
            return total


_RECENT_IN_DIR = "SELECT id FROM session WHERE directory = ? ORDER BY time_updated DESC LIMIT ?"
_LAST_MESSAGE = "SELECT data FROM message WHERE session_id = ? ORDER BY time_created DESC LIMIT 1"
# A question to the user (opencode's question tool) still without its answer: the session waits for you.
_ASKING = """
SELECT 1 FROM part
WHERE session_id = ?
  AND CASE WHEN json_valid(data) THEN json_extract(data, '$.tool') END = 'question'
  AND CASE WHEN json_valid(data) THEN json_extract(data, '$.state.status') END IN ('pending', 'running')
LIMIT 1
"""


def message_status(data: str | None) -> str | None:
    """Status from a session's last message: a prompt or an unfinished answer is working."""
    try:
        msg = json.loads(data or "")
    except ValueError:
        return None
    if not isinstance(msg, dict):
        return None
    if msg.get("role") == "user":
        return "running"
    if msg.get("error"):
        return "error"
    finished = isinstance(msg.get("time"), dict) and msg["time"].get("completed")
    return "idle" if finished and msg.get("finish") not in {"tool-calls", "tool_calls"} else "running"


def live_sessions(db_path: Path, processes: dict[int, str]) -> dict[str, Live]:
    """Per directory, its N most recently updated sessions are those of its N ``opencode`` processes."""
    groups = by_cwd(processes)
    if not groups or not db_path.is_file():
        return {}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        live: dict[str, Live] = {}
        for cwd, pids in groups.items():
            ids = [r[0] for r in conn.execute(_RECENT_IN_DIR, (cwd, len(pids)))]
            for sid, pid in zip(ids, pids, strict=False):
                last = conn.execute(_LAST_MESSAGE, (sid,)).fetchone()
                asking = conn.execute(_ASKING, (sid,)).fetchone() is not None
                live[sid] = Live(pid, "waiting" if asking else message_status(last[0] if last else None))
        return live
    finally:
        conn.close()


def scan_live(
    db_path: Path,
    bus: MessageBus,
    processes: dict[int, str] | None = None,
    terminals: Mapping[int, str] | None = None,
) -> int:
    """Mark opencode sessions with a running process online, every other one offline. Returns changed rows."""
    try:
        live = live_sessions(db_path, running(CLI) if processes is None else processes)
    except sqlite3.Error as exc:
        log.warning("opencode db not readable (%s): %s", db_path, exc)
        return 0
    return mark_live(bus, CLI, live, terminals)
