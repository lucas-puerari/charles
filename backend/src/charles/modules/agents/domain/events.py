"""Agents events."""

from dataclasses import dataclass

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class AgentCreated(Event):
    """An agent was created (``agent_id`` is ``None``: ids are assigned on flush)."""

    agent_id: int | None
    name: str


@dataclass(frozen=True)
class AgentUpdated(Event):
    """An agent's definition was replaced: its schedules use the new one from their next run."""

    agent_id: int | None
    name: str


@dataclass(frozen=True)
class AgentDeleted(Event):
    """An agent was deleted: its schedules go with it, its past runs stay, unlinked."""

    agent_id: int | None
    name: str
