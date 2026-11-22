"""The ``attention_item`` table: the inbox, what the providers report as needing the user."""

from sqlalchemy import JSON
from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table

from charles.database.orm.registry import metadata
from charles.database.orm.tables.provider import provider_table

attention_item_table = Table(
    "attention_item",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("provider_id", Integer, ForeignKey(provider_table.c.id, ondelete="CASCADE"), index=True),
    Column("source", String(32), nullable=False),
    Column("kind", String(40), nullable=False, index=True),
    Column("fingerprint", String(300), nullable=False, unique=True),
    Column("title", String(500), nullable=False),
    Column("url", String(1000)),
    Column("project", String(300)),
    Column("state", String(16), nullable=False, default="open", index=True),
    Column("snooze_until", DateTime(timezone=True)),
    Column("payload", JSON, nullable=False, default=dict),
    Column("first_seen_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("resolved_at", DateTime(timezone=True)),
    Column("seen_at", DateTime(timezone=True)),
)
