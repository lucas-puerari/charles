"""Agents read side: agents, and the prompt a run of an agent starts with."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.agent import agent_table
from charles.modules.agents.domain.model import Agent


def list_agents(session: Session) -> list[Agent]:
    """All agents, by name."""
    return list(session.scalars(select(Agent).order_by(agent_table.c.name)))


def get_agent(session: Session, agent_id: int) -> Agent:
    """An agent by id.

    Raises:
        NotFoundError: No such agent.
    """
    agent = session.get(Agent, agent_id)
    if agent is None:
        raise NotFoundError("Agent not found")
    return agent
