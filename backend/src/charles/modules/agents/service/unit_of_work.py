"""Agents unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.agents.domain.model import Agent
from charles.modules.agents.repository import AgentRepository


class AgentsUnitOfWork(GenericSqlAlchemyUnitOfWork[Agent, AgentRepository]):
    """A transaction over the agents."""

    repository_class = AgentRepository
