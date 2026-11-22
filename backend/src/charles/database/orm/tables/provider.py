"""The ``provider`` table: one row per catalog provider, with its settings and the cached CLI status."""

from sqlalchemy import JSON
from sqlalchemy import Boolean
from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table

from charles.database.orm.registry import metadata

provider_table = Table(
    "provider",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("kind", String(32), nullable=False, unique=True),
    Column("config", JSON, nullable=False, default=dict),
    Column("status", JSON, nullable=False, default=dict),
    Column("enabled", Boolean, nullable=False, default=False),
    Column("poll_seconds", Integer, nullable=False, default=120),
    Column("last_sync_at", DateTime(timezone=True)),
    Column("last_error", String(500)),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
