"""Agents routes: a prompt for a CLI, with an optional model.

Creating one runs nothing: use it from a session or schedule.
"""

from fastapi import APIRouter
from fastapi import Response
from fastapi import status
from sqlalchemy.orm import Session

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.interfaces.rest.agents.schemas.agent import AgentIn
from charles.interfaces.rest.agents.schemas.agent import AgentOut
from charles.modules.agents import views
from charles.modules.agents.domain.commands import CreateAgent
from charles.modules.agents.domain.commands import DeleteAgent
from charles.modules.agents.domain.commands import UpdateAgent
from charles.modules.agents.domain.model import Agent
from charles.modules.prompts import views as prompt_views

router = APIRouter()


def _out(session: Session, agent: Agent) -> AgentOut:
    fields = {k: getattr(agent, k) for k in AgentOut.model_fields if k != "prompt_name"}
    return AgentOut(**fields, prompt_name=prompt_views.get_prompt(session, agent.prompt_id).name)


def _read(database: DatabaseDep, agent_id: int) -> AgentOut:
    with database.session() as session:
        return _out(session, views.get_agent(session, agent_id))


@router.get("")
def list_agents(database: DatabaseDep) -> list[AgentOut]:
    """All agents, by name."""
    with database.session() as session:
        return [_out(session, a) for a in views.list_agents(session)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_agent(body: AgentIn, bus: MessageBusDep, database: DatabaseDep) -> AgentOut:
    """Create an agent."""
    agent_id = bus.handle(
        CreateAgent(
            name=body.name,
            cli=body.cli,
            prompt_id=body.prompt_id,
            model=body.model,
            effort=body.effort,
            allowed_tools=tuple(body.allowed_tools),
        )
    )
    return _read(database, agent_id)


@router.put("/{agent_id}")
def update_agent(agent_id: int, body: AgentIn, bus: MessageBusDep, database: DatabaseDep) -> AgentOut:
    """Replace an agent's definition; its schedules use the new one from their next run."""
    bus.handle(
        UpdateAgent(
            agent_id=agent_id,
            name=body.name,
            cli=body.cli,
            prompt_id=body.prompt_id,
            model=body.model,
            effort=body.effort,
            allowed_tools=tuple(body.allowed_tools),
        )
    )
    return _read(database, agent_id)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: int, bus: MessageBusDep) -> Response:
    """Delete an agent and its schedules. Past runs stay, unlinked; a run in progress is not stopped."""
    bus.handle(DeleteAgent(agent_id=agent_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
