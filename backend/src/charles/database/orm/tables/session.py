"""Sessions tables: agent sessions, their usage per local day, the ingest cursors and the archived transcripts.

``agent_session`` keeps metadata, counters and pointers. A session's conversation is kept as its CLI wrote it,
compressed, in ``session_transcript_chunk`` (``charles.modules.sessions.service.archive``): the CLIs delete their own
files after a while (Claude Code after 30 days), and a transcript can hold secrets, so the database stays private
(``~/.charles`` is ``0700``).
"""

from sqlalchemy import JSON
from sqlalchemy import Boolean
from sqlalchemy import Column
from sqlalchemy import Date
from sqlalchemy import DateTime
from sqlalchemy import Float
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import LargeBinary
from sqlalchemy import String
from sqlalchemy import Table
from sqlalchemy import UniqueConstraint
from sqlalchemy import false

from charles.database.orm.registry import metadata

agent_session_table = Table(
    "agent_session",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("cli", String(32), nullable=False, index=True),
    Column("external_id", String(128), nullable=False),
    Column("project_dir", String(1024), index=True),
    Column("title", String(300)),
    Column("model", String(128)),
    Column("status", String(16), nullable=False, default="idle", index=True),
    Column("status_at", DateTime(timezone=True)),
    Column("started_at", DateTime(timezone=True)),
    Column("last_event_at", DateTime(timezone=True), index=True),
    Column("turns", Integer, nullable=False, default=0),
    Column("requests", Integer, nullable=False, default=0),
    Column("tokens_in", Integer, nullable=False, default=0),
    Column("tokens_out", Integer, nullable=False, default=0),
    Column("cache_read", Integer, nullable=False, default=0),
    Column("cache_write", Integer, nullable=False, default=0),
    Column("cost", Float, nullable=False, default=0.0),
    Column("source_path", String(1024)),
    Column("origin", String(16), nullable=False, default="terminal"),
    Column("pid", Integer),
    Column("pid_started", String(64)),
    Column("online", Boolean, nullable=False, default=False, index=True),
    Column("headless", Boolean, nullable=False, default=False, server_default=false()),
    Column("terminal", String(128)),
    Column("context_tokens", Integer, nullable=False, default=0, server_default="0"),
    UniqueConstraint("cli", "external_id", name="uq_agent_session_cli_external"),
)

session_usage_daily_table = Table(
    "session_usage_daily",
    metadata,
    Column("session_id", Integer, ForeignKey("agent_session.id", ondelete="CASCADE"), primary_key=True),
    Column("day", Date, primary_key=True, index=True),
    Column("requests", Integer, nullable=False, default=0),
    Column("turns", Integer, nullable=False, default=0),
    Column("tokens_in", Integer, nullable=False, default=0),
    Column("tokens_out", Integer, nullable=False, default=0),
    Column("cache_read", Integer, nullable=False, default=0),
    Column("cache_write", Integer, nullable=False, default=0),
    Column("cost", Float, nullable=False, default=0.0),
)

ingest_cursor_table = Table(
    "ingest_cursor",
    metadata,
    Column("source", String(32), primary_key=True),
    Column("key", String(1024), primary_key=True),
    Column("offset", Integer, nullable=False, default=0),
    Column("size", Integer, nullable=False, default=0),
    Column("mtime", Float, nullable=False, default=0.0),
    Column("state", JSON, nullable=False, default=dict),
)

session_transcript_table = Table(
    "session_transcript",
    metadata,
    Column("session_id", Integer, ForeignKey("agent_session.id", ondelete="CASCADE"), primary_key=True),
    # How far the archive reaches: a byte offset of the source file, or the source's last update (opencode, in ms).
    Column("version", Integer, nullable=False, default=0),
    Column("raw_bytes", Integer, nullable=False, default=0),
    Column("stored_bytes", Integer, nullable=False, default=0),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

session_transcript_chunk_table = Table(
    "session_transcript_chunk",
    metadata,
    Column("session_id", Integer, ForeignKey("agent_session.id", ondelete="CASCADE"), primary_key=True),
    Column("start_offset", Integer, primary_key=True),
    Column("end_offset", Integer, nullable=False),
    Column("raw_bytes", Integer, nullable=False),
    Column("data", LargeBinary, nullable=False),
)
