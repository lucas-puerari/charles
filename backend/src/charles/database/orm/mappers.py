"""Map every bounded context's domain models onto their tables (imperative mappings).

The tables (``charles/database/orm/tables/<name>.py``) know nothing of the domain, so a module that reads a
table never imports another module's domain through it. The entry points (``create_app``, the migrations,
the tests) call :func:`start_mappers` once before opening the database.
"""

from sqlalchemy.orm import relationship

from charles.database.orm.helpers.mapping import register_aggregate_load_event
from charles.database.orm.registry import mapper
from charles.database.orm.tables import setting as _setting  # ruff: ignore[unused-import] - a table with no mapper
from charles.database.orm.tables.agent import agent_table
from charles.database.orm.tables.inbox import attention_item_table
from charles.database.orm.tables.prompt import prompt_revision_table
from charles.database.orm.tables.prompt import prompt_table
from charles.database.orm.tables.proposal import proposal_table
from charles.database.orm.tables.provider import provider_table
from charles.database.orm.tables.schedule import schedule_table
from charles.database.orm.tables.session import agent_session_table
from charles.database.orm.tables.session import ingest_cursor_table
from charles.database.orm.tables.session import session_usage_daily_table
from charles.database.orm.tables.task import task_table
from charles.modules.agents.domain.model import Agent
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.domain.model import PromptRevision
from charles.modules.proposals.domain.model import Proposal
from charles.modules.providers.domain.model import Provider
from charles.modules.schedules.domain.model import Schedule
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import IngestCursor
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.tasks.domain.model import Task

_started = False


def map_prompts() -> None:
    """Map the ``Prompt`` aggregate root and its ``PromptRevision`` entities (oldest version first)."""
    mapper.map_imperatively(PromptRevision, prompt_revision_table)
    mapper.map_imperatively(
        Prompt,
        prompt_table,
        properties={
            "revisions": relationship(
                PromptRevision,
                order_by=prompt_revision_table.c.version,
                cascade="all, delete-orphan",
                passive_deletes=True,
            )
        },
    )
    register_aggregate_load_event(Prompt)


def map_agents() -> None:
    """Map the ``Agent`` aggregate root (no relationships: schedules and runs follow through foreign keys)."""
    mapper.map_imperatively(Agent, agent_table)
    register_aggregate_load_event(Agent)


def map_sessions() -> None:
    """Map the session aggregate and the module's entities onto their tables (called by ``start_mappers``)."""
    mapper.map_imperatively(AgentSession, agent_session_table)
    register_aggregate_load_event(AgentSession)
    mapper.map_imperatively(SessionUsageDaily, session_usage_daily_table)
    mapper.map_imperatively(IngestCursor, ingest_cursor_table)


def map_providers() -> None:
    """Map the :class:`Provider` aggregate onto its table."""
    mapper.map_imperatively(Provider, provider_table)
    register_aggregate_load_event(Provider)


def map_inbox() -> None:
    """Map the :class:`AttentionItem` aggregate onto its table."""
    mapper.map_imperatively(AttentionItem, attention_item_table)
    register_aggregate_load_event(AttentionItem)


def map_tasks() -> None:
    """Map the ``Task`` aggregate root (no relationships: sessions, agents and proposals follow by id)."""
    mapper.map_imperatively(Task, task_table)
    register_aggregate_load_event(Task)


def map_schedules() -> None:
    """Map the ``Schedule`` aggregate root (no relationships: its agent and runs follow by id)."""
    mapper.map_imperatively(Schedule, schedule_table)
    register_aggregate_load_event(Schedule)


def map_proposals() -> None:
    """Map the ``Proposal`` aggregate root (the runs it follows are read by id)."""
    mapper.map_imperatively(Proposal, proposal_table)
    register_aggregate_load_event(Proposal)


def start_mappers() -> None:
    """Map every bounded context's domain models to their tables (once per process)."""
    global _started  # ruff: ignore[global-statement] - mapping is process-wide and must run once
    if _started:
        return
    _started = True
    map_prompts()
    map_agents()
    map_sessions()
    map_providers()
    map_inbox()
    map_tasks()
    map_schedules()
    map_proposals()
