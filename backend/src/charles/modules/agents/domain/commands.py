"""Agents commands."""

from dataclasses import dataclass

from charles.core.module.domain.commands import Command


@dataclass(frozen=True)
class CreateAgent(Command):
    """Create an agent (validated by the aggregate)."""

    name: str
    cli: str
    prompt_id: int
    model: str | None = None
    effort: str | None = None
    allowed_tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class UpdateAgent(Command):
    """Replace an agent's definition (the whole of it)."""

    agent_id: int
    name: str
    cli: str
    prompt_id: int
    model: str | None = None
    effort: str | None = None
    allowed_tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class DeleteAgent(Command):
    """Delete an agent and its schedules; past runs stay, unlinked, and a run in progress is not stopped."""

    agent_id: int
