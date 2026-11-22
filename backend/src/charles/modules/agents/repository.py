"""Agents repository: agents, and what the aggregate checks a definition against."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.core.repository import AbstractRepository
from charles.database.orm.tables.agent import agent_table
from charles.database.orm.tables.prompt import prompt_table
from charles.modules.agents.domain.model import Agent


class AgentRepository(AbstractRepository[Agent]):
    """Load and store agents; also what their definitions are checked against (see ``AgentChecks``)."""

    id_not_found_message = "Agent not found"

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[Agent]:
        return list(self.session.scalars(select(Agent).order_by(agent_table.c.name)))

    def _get_by_id(self, entity_id: int) -> Agent | None:
        return self.session.get(Agent, entity_id)

    def _add(self, entity: Agent) -> None:
        self.session.add(entity)

    def _delete(self, entity: Agent) -> None:
        self.session.delete(entity)

    def get(self, agent_id: int) -> Agent:
        """The agent (tracked).

        Raises:
            NotFoundError: No such agent.
        """
        agent = self.get_by_id(agent_id)
        if agent is None:
            raise NotFoundError(self.id_not_found_message)
        return agent

    def prompt_exists(self, prompt_id: int) -> bool:
        """Whether the prompt exists."""
        return self.session.scalar(select(prompt_table.c.id).where(prompt_table.c.id == prompt_id)) is not None

    def name_taken(self, name: str, agent_id: int | None) -> bool:
        """Whether an agent other than ``agent_id`` is called ``name``."""
        query = select(agent_table.c.id).where(agent_table.c.name == name, agent_table.c.id != agent_id)
        return self.session.scalar(query) is not None
