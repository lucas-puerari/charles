"""Agents: the ``agent`` table (aggregate root).

``agent.prompt_id`` points to ``prompt`` (RESTRICT: a prompt in use cannot be deleted). ``schedule.agent_id``
(CASCADE) and ``task.agent_id`` (SET NULL) point here from other contexts: deleting an agent deletes its
schedules in the database and unlinks its runs.
"""

from sqlalchemy import JSON
from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table

from charles.database.orm.registry import metadata
from charles.database.orm.tables import prompt as _prompt  # ruff: ignore[unused-import] - agent.prompt_id targets it

agent_table = Table(
    "agent",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=False, unique=True),
    Column("cli", String(32), nullable=False),
    Column("prompt_id", Integer, ForeignKey("prompt.id", ondelete="RESTRICT"), nullable=False, index=True),
    Column("model", String(200), nullable=True),
    Column("effort", String(32), nullable=True),
    # Permission rules its CLI may use without asking, e.g. "Bash(git:*)" (claude only).
    Column("allowed_tools", JSON, nullable=False, default=list, server_default="[]"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
