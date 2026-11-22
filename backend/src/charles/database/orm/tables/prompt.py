"""Prompts: the ``prompt`` table (aggregate root) and ``prompt_revision`` (its versions, append-only).

``agent.prompt_id`` (RESTRICT) and ``task.prompt_id`` (SET NULL) point to ``prompt`` from other contexts.
Revisions go with their prompt through ``ON DELETE CASCADE`` (``passive_deletes``: never loaded to delete).
"""

from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table
from sqlalchemy import UniqueConstraint

from charles.database.orm.registry import metadata

prompt_table = Table(
    "prompt",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=False, unique=True),
    Column("body", String(20000), nullable=False),
    # The inbox item kind whose sessions start from this prompt (``{{url}}`` and co. filled in), if any.
    Column("use_for", String(32), nullable=True, unique=True),
    Column("version", Integer, nullable=False, default=1, server_default="1"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

prompt_revision_table = Table(
    "prompt_revision",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("prompt_id", Integer, ForeignKey("prompt.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("version", Integer, nullable=False),
    Column("name", String(100), nullable=False),
    Column("body", String(20000), nullable=False),
    Column("reason", String(2000), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("prompt_id", "version", name="uq_prompt_revision_version"),
)
