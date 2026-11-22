"""The ``setting`` key/value table: small platform settings (profile, workspace)."""

from sqlalchemy import JSON
from sqlalchemy import Column
from sqlalchemy import String
from sqlalchemy import Table

from charles.database.orm.registry import metadata

setting_table = Table(
    "setting",
    metadata,
    Column("key", String(64), primary_key=True),
    Column("value", JSON, nullable=False),
)
