"""Proposals: the ``proposal`` table, decisions an agent left to the user (aggregate root ``Proposal``).

``ux_proposal_active_key`` keeps at most one active (not resolved) proposal per key, even when two runs propose on
the same subject at once. ``proposal.task_id`` points to ``task``; ``task.proposal_id`` points back here.
"""

from sqlalchemy import JSON
from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import ForeignKey
from sqlalchemy import Index
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table
from sqlalchemy import text

from charles.database.orm.registry import metadata
from charles.database.orm.tables import task as _task  # ruff: ignore[unused-import] - proposal.task_id targets it

proposal_table = Table(
    "proposal",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("kind", String(16), nullable=False, default="gitlab"),  # gitlab | run
    Column("key", String(1100), nullable=False, index=True),
    # The inbox item it belongs to: "group/project!iid", a Notion task's ref, or "run-<id>" with no item.
    Column("ref", String(300), nullable=False, index=True),
    Column("project", String(300), nullable=False),
    Column("url", String(1000)),  # the thread, or the page the decision is about
    Column("project_dir", String(1024)),
    Column("title", String(500), nullable=False),
    Column("reason", String(4000), nullable=False),
    Column("options", JSON, nullable=False, default=list),  # [{label, detail}]
    Column("recommended", Integer),  # index in ``options``
    Column("status", String(16), nullable=False, default="open", index=True),  # open | answered | resolved
    Column("messages", JSON, nullable=False, default=list),
    # The run that proposed it, then the one that continues it: its session and worktree are resumed.
    Column("task_id", Integer, ForeignKey("task.id", ondelete="SET NULL")),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("resolved_at", DateTime(timezone=True)),
    Index("ux_proposal_active_key", "key", unique=True, sqlite_where=text("status != 'resolved'")),
)
