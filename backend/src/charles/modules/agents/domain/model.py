"""Agent aggregate: a named prompt (by id) for a CLI, with an optional model, effort and allowed tools.

An agent is not bound to a repository: that is chosen per run (schedules work across the workspace).
Its prompt is read when it runs, so edits of the prompt apply from the next run.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.modules.agents.domain.events import AgentCreated
from charles.modules.agents.domain.events import AgentDeleted
from charles.modules.agents.domain.events import AgentUpdated


class AgentLookups(Protocol):
    """What the aggregate needs to know about prompts and other agents (the repository provides it)."""

    def prompt_exists(self, prompt_id: int) -> bool:
        """Whether the prompt exists."""
        ...

    def name_taken(self, name: str, agent_id: int | None) -> bool:
        """Whether an agent other than ``agent_id`` is called ``name``."""
        ...


class CliRules(Protocol):
    """The options each agent CLI takes (``charles.integrations.agent_cli.rules`` provides them)."""

    def check_cli(self, cli: str) -> None:
        """Raise ``DomainValidationError`` for a CLI Charles cannot start."""
        ...

    def clean_model(self, model: str | None) -> str | None:
        """The model stripped, ``None`` for blank; ``DomainValidationError`` if it is not a model id."""
        ...

    def clean_effort(self, cli: str, effort: str | None) -> str | None:
        """The effort stripped, ``None`` for blank; ``DomainValidationError`` if ``cli`` does not take it."""
        ...

    def clean_allowed_tools(self, tools: Sequence[str]) -> list[str]:
        """The permission rules stripped and de-duplicated; ``DomainValidationError`` for an invalid one."""
        ...


@dataclass(frozen=True)
class _Definition:
    """A definition that passed the checks, with its values cleaned."""

    name: str
    cli: str
    prompt_id: int
    model: str | None
    effort: str | None
    allowed_tools: list[str]


def compose(prompt: str, instructions: str) -> str:
    """The agent's prompt first, then the instructions of this run."""
    return "\n\n".join(p for p in (prompt.strip(), instructions.strip()) if p)


class Agent(BaseAggregateRoot):
    """A named agent: a prompt for a CLI, optionally with a model (the CLI's default otherwise).

    ``allowed_tools``: permission rules its CLI may use without asking, e.g. ``Bash(git:*)`` (claude only).
    """

    id: int | None

    def __init__(  # ruff: ignore[too-many-parameters]
        self,
        *,
        name: str,
        cli: str,
        prompt_id: int,
        model: str | None = None,
        effort: str | None = None,
        allowed_tools: list[str] | None = None,
        created_at: datetime,
        updated_at: datetime,
    ) -> None:
        """An agent as stored; use :meth:`create` for input to validate."""
        super().__init__()
        self.id = None
        self.name = name
        self.cli = cli
        self.prompt_id = prompt_id
        self.model = model
        self.effort = effort
        self.allowed_tools = allowed_tools if allowed_tools is not None else []
        self.created_at = created_at
        self.updated_at = updated_at

    @classmethod
    def create(  # ruff: ignore[too-many-parameters]
        cls,
        *,
        name: str,
        cli: str,
        prompt_id: int,
        model: str | None,
        effort: str | None,
        allowed_tools: Sequence[str],
        at: datetime,
        lookups: AgentLookups,
        rules: CliRules,
    ) -> "Agent":
        """A new agent, if the checks of :meth:`update` pass."""
        definition = _check(
            None,
            name=name,
            cli=cli,
            prompt_id=prompt_id,
            model=model,
            effort=effort,
            allowed_tools=allowed_tools,
            lookups=lookups,
            rules=rules,
        )
        agent = cls(
            name=definition.name,
            cli=definition.cli,
            prompt_id=definition.prompt_id,
            model=definition.model,
            effort=definition.effort,
            allowed_tools=definition.allowed_tools,
            created_at=at,
            updated_at=at,
        )
        agent.events.append(AgentCreated(agent_id=None, name=agent.name))
        return agent

    def update(  # ruff: ignore[too-many-parameters]
        self,
        *,
        name: str,
        cli: str,
        prompt_id: int,
        model: str | None,
        effort: str | None,
        allowed_tools: Sequence[str],
        at: datetime,
        lookups: AgentLookups,
        rules: CliRules,
    ) -> None:
        """Replace the definition; its schedules use the new one from their next run.

        Checked in this order, the first failure wins and nothing changes:
        blank name (``DomainValidationError``), unknown prompt (``NotFoundError``), a CLI Charles cannot
        start (``DomainValidationError``), another agent with that name (``InvalidOperationError``), then
        the model, effort and allowed tools the CLI takes (``DomainValidationError``).
        """
        definition = _check(
            self,
            name=name,
            cli=cli,
            prompt_id=prompt_id,
            model=model,
            effort=effort,
            allowed_tools=allowed_tools,
            lookups=lookups,
            rules=rules,
        )
        self.name, self.cli, self.prompt_id = definition.name, definition.cli, definition.prompt_id
        self.model, self.effort, self.allowed_tools = definition.model, definition.effort, definition.allowed_tools
        self.updated_at = at
        self.events.append(AgentUpdated(agent_id=self.id, name=self.name))

    def delete(self) -> None:
        """Record the deletion: its schedules go with it, its past runs stay, unlinked."""
        self.events.append(AgentDeleted(agent_id=self.id, name=self.name))


def _check(  # ruff: ignore[too-many-parameters]
    current: Agent | None,
    *,
    name: str,
    cli: str,
    prompt_id: int,
    model: str | None,
    effort: str | None,
    allowed_tools: Sequence[str],
    lookups: AgentLookups,
    rules: CliRules,
) -> _Definition:
    """The definition with its values cleaned, if ``current`` (``None``: a new agent) may take it."""
    name = name.strip()
    if not name:
        raise DomainValidationError("Name cannot be blank")
    if not lookups.prompt_exists(prompt_id):
        raise NotFoundError("Prompt not found")
    rules.check_cli(cli)
    if lookups.name_taken(name, None if current is None else current.id):
        raise InvalidOperationError(f"An agent called {name!r} already exists")
    return _Definition(
        name=name,
        cli=cli,
        prompt_id=prompt_id,
        model=rules.clean_model(model),
        effort=rules.clean_effort(cli, effort),
        allowed_tools=rules.clean_allowed_tools(allowed_tools),
    )
