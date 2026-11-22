"""Prompts events."""

from dataclasses import dataclass

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class PromptChanged(Event):
    """A prompt got a new version: agents using it run with it from their next run.

    ``prompt_id`` is ``None`` for a prompt created in this transaction (ids are assigned on flush).
    """

    prompt_id: int | None
    name: str
    version: int


@dataclass(frozen=True)
class PromptDeleted(Event):
    """A prompt was deleted, with its revisions."""

    prompt_id: int | None
    name: str
