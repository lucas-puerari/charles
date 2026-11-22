"""Agents command handlers, with an in-memory repository."""

import pytest

from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.modules.agents.domain.commands import CreateAgent
from charles.modules.agents.domain.commands import DeleteAgent
from charles.modules.agents.domain.commands import UpdateAgent
from charles.modules.agents.domain.events import AgentCreated
from charles.modules.agents.domain.events import AgentDeleted
from charles.modules.agents.domain.events import AgentUpdated
from charles.modules.agents.domain.model import Agent
from charles.modules.agents.service.handlers.command_handlers import create_agent
from charles.modules.agents.service.handlers.command_handlers import delete_agent
from charles.modules.agents.service.handlers.command_handlers import update_agent
from tests.utils.fakes import FakeUnitOfWork


class InMemoryAgents:
    """The repository's interface over a dict; ``add`` assigns the next id, like a flush."""

    def __init__(self) -> None:
        self.seen: dict[int, Agent] = {}
        self.stored: dict[int, Agent] = {}
        self.prompts = {1, 2}

    def get(self, agent_id: int) -> Agent:
        if agent_id not in self.stored:
            raise NotFoundError("Agent not found")
        agent = self.stored[agent_id]
        self.seen[id(agent)] = agent
        return agent

    def add(self, agent: Agent) -> None:
        agent.id = len(self.stored) + 1
        self.stored[agent.id] = agent
        self.seen[id(agent)] = agent

    def delete(self, agent: Agent) -> None:
        assert agent.id is not None
        del self.stored[agent.id]

    def prompt_exists(self, prompt_id: int) -> bool:
        return prompt_id in self.prompts

    def name_taken(self, name: str, agent_id: int | None) -> bool:
        return any(a.name == name and a.id != agent_id for a in self.stored.values())


class OpenRules:
    """``CliRules`` that take anything as given (the handler passes them to the aggregate)."""

    def check_cli(self, cli: str) -> None:
        pass

    def clean_model(self, model: str | None) -> str | None:
        return model

    def clean_effort(self, cli: str, effort: str | None) -> str | None:
        return effort

    def clean_allowed_tools(self, tools) -> list[str]:
        return list(tools)


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork(InMemoryAgents())


def test_create_returns_the_id(uow):
    first = create_agent(CreateAgent(name="Triage", cli="claude", prompt_id=1, allowed_tools=("Bash(git:*)",)), uow)
    second = create_agent(CreateAgent(name="Nightly", cli="pi", prompt_id=2), uow)
    stored = uow.repository.stored
    assert (first, second) == (1, 2)
    assert (stored[first].allowed_tools, stored[second].cli) == (["Bash(git:*)"], "pi")
    assert uow.committed == 2
    assert uow.collect_new_events() == [
        AgentCreated(agent_id=None, name="Triage"),
        AgentCreated(agent_id=None, name="Nightly"),
    ]


def test_create_takes_the_rules_it_is_given(uow):
    agent_id = create_agent(CreateAgent(name="Any", cli="mine", prompt_id=1, effort="huge"), uow, OpenRules())
    assert (uow.repository.stored[agent_id].cli, uow.repository.stored[agent_id].effort) == ("mine", "huge")


def test_create_refused_commits_nothing(uow):
    create_agent(CreateAgent(name="Triage", cli="claude", prompt_id=1), uow)
    with pytest.raises(InvalidOperationError):
        create_agent(CreateAgent(name="Triage", cli="claude", prompt_id=1), uow)
    with pytest.raises(NotFoundError, match="Prompt not found"):
        create_agent(CreateAgent(name="Other", cli="claude", prompt_id=9), uow)
    assert (uow.committed, len(uow.repository.stored)) == (1, 1)


def test_update_replaces_the_definition(uow):
    agent_id = create_agent(CreateAgent(name="Triage", cli="claude", prompt_id=1, model="opus"), uow)
    uow.collect_new_events()
    update_agent(UpdateAgent(agent_id=agent_id, name="Triage", cli="pi", prompt_id=2), uow)
    agent = uow.repository.stored[agent_id]
    assert (agent.cli, agent.prompt_id, agent.model) == ("pi", 2, None)
    assert uow.committed == 2
    assert uow.collect_new_events() == [AgentUpdated(agent_id=agent_id, name="Triage")]
    with pytest.raises(NotFoundError, match="Agent not found"):
        update_agent(UpdateAgent(agent_id=99, name="Triage", cli="claude", prompt_id=1), uow)


def test_update_with_rules(uow):
    agent_id = create_agent(CreateAgent(name="Triage", cli="claude", prompt_id=1), uow)
    update_agent(
        UpdateAgent(agent_id=agent_id, name="Triage", cli="mine", prompt_id=1),
        uow,
        OpenRules(),
    )
    assert uow.repository.stored[agent_id].cli == "mine"


def test_delete(uow):
    agent_id = create_agent(CreateAgent(name="Triage", cli="claude", prompt_id=1), uow)
    uow.collect_new_events()
    delete_agent(DeleteAgent(agent_id=agent_id), uow)
    assert uow.repository.stored == {}
    assert uow.collect_new_events() == [AgentDeleted(agent_id=agent_id, name="Triage")]
    with pytest.raises(NotFoundError):
        delete_agent(DeleteAgent(agent_id=agent_id), uow)
