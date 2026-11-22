"""Agents command handlers.

``rules`` (the options each CLI takes) defaults to the real CLIs; tests may pass their own.
"""

from charles.core.clock import now
from charles.core.registry import command_handler
from charles.integrations.agent_cli.rules import AGENT_CLI_RULES
from charles.modules.agents.domain.commands import CreateAgent
from charles.modules.agents.domain.commands import DeleteAgent
from charles.modules.agents.domain.commands import UpdateAgent
from charles.modules.agents.domain.model import Agent
from charles.modules.agents.domain.model import CliRules
from charles.modules.agents.service.unit_of_work import AgentsUnitOfWork


@command_handler(CreateAgent)
def create_agent(cmd: CreateAgent, agents_uow: AgentsUnitOfWork, rules: CliRules = AGENT_CLI_RULES) -> int | None:
    """Create an agent and return its id."""
    with agents_uow:
        repository = agents_uow.repository
        agent = Agent.create(
            name=cmd.name,
            cli=cmd.cli,
            prompt_id=cmd.prompt_id,
            model=cmd.model,
            effort=cmd.effort,
            allowed_tools=cmd.allowed_tools,
            at=now(),
            lookups=repository,
            rules=rules,
        )
        repository.add(agent)
        agents_uow.commit()
        return agent.id


@command_handler(UpdateAgent)
def update_agent(cmd: UpdateAgent, agents_uow: AgentsUnitOfWork, rules: CliRules = AGENT_CLI_RULES) -> None:
    """Replace an agent's definition; its schedules use the new one from their next run."""
    with agents_uow:
        repository = agents_uow.repository
        repository.get(cmd.agent_id).update(
            name=cmd.name,
            cli=cmd.cli,
            prompt_id=cmd.prompt_id,
            model=cmd.model,
            effort=cmd.effort,
            allowed_tools=cmd.allowed_tools,
            at=now(),
            lookups=repository,
            rules=rules,
        )
        agents_uow.commit()


@command_handler(DeleteAgent)
def delete_agent(cmd: DeleteAgent, agents_uow: AgentsUnitOfWork) -> None:
    """Delete an agent: the database deletes its schedules and unlinks its runs; a run in progress goes on."""
    with agents_uow:
        repository = agents_uow.repository
        agent = repository.get(cmd.agent_id)
        agent.delete()
        repository.delete(agent)
        agents_uow.commit()
