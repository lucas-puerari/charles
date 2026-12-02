"""Tasks: the ``task`` table, the runs Charles starts (aggregate root ``Task``).

``task.schedule_id`` and ``task.proposal_id`` point to the ``schedule`` and ``proposal`` tables
(``orm/tables/schedule.py``, ``orm/tables/proposal.py``), loaded by ``start_mappers`` before any flush.
``proposal.task_id`` points back here, hence ``use_alter`` on ``fk_task_proposal``.
"""

from sqlalchemy import JSON
from sqlalchemy import Column
from sqlalchemy import DateTime
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table

from charles.database.orm.registry import metadata
from charles.database.orm.tables import agent as _agent  # ruff: ignore[unused-import] - task.agent_id targets it
from charles.database.orm.tables import inbox as _inbox  # ruff: ignore[unused-import] - task.source_item_id targets it
from charles.database.orm.tables import prompt as _prompt  # ruff: ignore[unused-import] - task.prompt_id targets it
from charles.database.orm.tables import schedule as _schedule  # ruff: ignore[unused-import] - task.schedule_id targets it
from charles.database.orm.tables import session as _session  # ruff: ignore[unused-import] - task.session_id targets it

task_table = Table(
    "task",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("title", String(300), nullable=False),
    Column("prompt", String(20000), nullable=False),
    Column("project_dir", String(1024), nullable=False, index=True),
    Column("cli", String(32)),
    Column("model", String(200)),
    Column("effort", String(32)),
    Column("allowed_tools", JSON, nullable=False, default=list, server_default="[]"),
    Column("mode", String(16), nullable=False, default="manual"),
    Column("status", String(16), nullable=False, default="queued", index=True),
    Column("session_id", Integer, ForeignKey("agent_session.id", ondelete="SET NULL")),
    Column("source_item_id", Integer, ForeignKey("attention_item.id", ondelete="SET NULL")),
    Column("agent_id", Integer, ForeignKey("agent.id", ondelete="SET NULL"), index=True),
    Column("schedule_id", Integer, ForeignKey("schedule.id", ondelete="SET NULL"), index=True),
    # The prompt (and its version) the run started from: the agent's, or the inbox item kind's.
    Column("prompt_id", Integer, ForeignKey("prompt.id", ondelete="SET NULL"), index=True),
    Column("prompt_version", Integer),
    Column("result", String(2000)),
    # A review run that found nothing to report: the head commit it reviewed (``charles review-clean``).
    Column("clean_sha", String(40)),
    Column("worktree_path", String(1024)),
    Column("pid", Integer),
    Column("exit_code", Integer),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("claimed_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    # A run that continues a proposal (the user's answer): which one, and the CLI session it resumes.
    Column(
        "proposal_id",
        Integer,
        ForeignKey("proposal.id", ondelete="SET NULL", use_alter=True, name="fk_task_proposal"),
        index=True,
    ),
    Column("resume_external_id", String(200)),
    # How long the run may take before the runner closes it as failed (its schedule's limit; none: no limit).
    Column("max_run_minutes", Integer),
)
