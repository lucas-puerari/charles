"""Schedules: the ``schedule`` table (aggregate root ``Schedule``).

``schedule.agent_id`` cascades: deleting an agent deletes its schedules in the database. ``task.schedule_id``
(SET NULL) points here from the tasks context: deleting a schedule unlinks its runs.
"""

from sqlalchemy import Boolean
from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table
from sqlalchemy import false

from charles.database.orm.registry import metadata
from charles.database.orm.tables import agent as _agent  # ruff: ignore[unused-import] - schedule.agent_id targets it

schedule_table = Table(
    "schedule",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("agent_id", Integer, ForeignKey("agent.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("every_minutes", Integer),
    Column("daily_at", String(5)),
    Column("enabled", Boolean, nullable=False, default=True),
    Column("next_run_at", DateTime(timezone=True), index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("active_from", String(5)),
    Column("active_to", String(5)),
    Column("weekdays_only", Boolean, nullable=False, default=False, server_default=false()),
    Column("change_command", String(1000)),
    Column("change_key", String(64)),
    Column("fired_at", DateTime(timezone=True)),
    Column("skipped_at", DateTime(timezone=True)),
    Column("max_run_minutes", Integer),
)
