"""Agent aggregate: creation, replacement and deletion, the order of its checks, and compose."""

from datetime import UTC
from datetime import datetime

from charles.integrations.agent_cli.rules import AGENT_CLI_RULES
from charles.modules.agents.domain.events import AgentCreated
from charles.modules.agents.domain.events import AgentDeleted
from charles.modules.agents.domain.events import AgentUpdated
from charles.modules.agents.domain.model import Agent
from charles.modules.agents.domain.model import compose

T0 = datetime(2026, 11, 1, tzinfo=UTC)
T1 = datetime(2026, 11, 2, tzinfo=UTC)


class Lookups:
    """``AgentLookups`` with fixed answers; records the names asked about."""

    def __init__(self, *, prompts: frozenset[int] = frozenset({1, 2}), taken: frozenset[str] = frozenset()) -> None:
        self.prompts = prompts
        self.taken = taken
        self.asked: list[tuple[str, int | None]] = []

    def prompt_exists(self, prompt_id: int) -> bool:
        return prompt_id in self.prompts

    def name_taken(self, name: str, agent_id: int | None) -> bool:
        self.asked.append((name, agent_id))
        return name in self.taken


def definition(**kw: object) -> dict[str, object]:
    return {
        "name": "Triage",
        "cli": "claude",
        "prompt_id": 1,
        "model": None,
        "effort": None,
        "allowed_tools": (),
    } | kw


def new(lookups: Lookups | None = None, **kw: object) -> Agent:
    return Agent.create(**definition(**kw), at=T0, lookups=lookups or Lookups(), rules=AGENT_CLI_RULES)


def test_compose():
    assert compose(" Master \n", "  do it ") == "Master\n\ndo it"
    assert compose("Master", "") == "Master"


def test_stored_agent_defaults():
    agent = Agent(name="Triage", cli="claude", prompt_id=1, created_at=T0, updated_at=T0)
    assert (agent.id, agent.model, agent.effort, agent.allowed_tools, agent.events) == (None, None, None, [], [])


def test_create_cleans_the_definition():
    lookups = Lookups()
    agent = new(
        lookups, name=" Triage ", model=" opus ", effort=" high ", allowed_tools=(" Bash(git:*) ", "Bash(git:*)")
    )
    assert (agent.name, agent.cli, agent.prompt_id) == ("Triage", "claude", 1)
    assert (agent.model, agent.effort, agent.allowed_tools) == ("opus", "high", ["Bash(git:*)"])
    assert (agent.created_at, agent.updated_at) == (T0, T0)
    assert agent.events == [AgentCreated(agent_id=None, name="Triage")]
    assert lookups.asked == [("Triage", None)]


def test_blank_values_mean_the_cli_default():
    agent = new(model="  ", effort=" ")
    assert (agent.model, agent.effort, agent.allowed_tools) == (None, None, [])


def test_update_replaces_the_definition():
    lookups = Lookups()
    agent = new(lookups)
    agent.id = 7
    agent.update(
        **definition(name=" Nightly ", cli="pi", prompt_id=2, effort="off"),
        at=T1,
        lookups=lookups,
        rules=AGENT_CLI_RULES,
    )
    assert (agent.name, agent.cli, agent.prompt_id, agent.effort) == ("Nightly", "pi", 2, "off")
    assert (agent.created_at, agent.updated_at) == (T0, T1)
    assert agent.events[-1] == AgentUpdated(agent_id=7, name="Nightly")
    assert lookups.asked[-1] == ("Nightly", 7)


def test_delete_records_the_event():
    agent = new()
    agent.id = 3
    agent.delete()
    assert agent.events[-1] == AgentDeleted(agent_id=3, name="Triage")
