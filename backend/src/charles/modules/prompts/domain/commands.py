"""Prompts commands. ``item_kinds``: the inbox item kinds of the provider catalog (what ``use_for`` may name)."""

from dataclasses import dataclass

from charles.core.module.domain.commands import Command


@dataclass(frozen=True)
class CreatePrompt(Command):
    """Create a prompt at version 1 (validated by the aggregate)."""

    name: str
    body: str
    item_kinds: frozenset[str]
    use_for: str | None = None


@dataclass(frozen=True)
class UpdatePrompt(Command):
    """Replace a prompt; a new name or text makes a new version."""

    prompt_id: int
    name: str
    body: str
    item_kinds: frozenset[str]
    use_for: str | None = None


@dataclass(frozen=True)
class RestorePrompt(Command):
    """Bring back the name and text of ``version`` as a new version."""

    prompt_id: int
    version: int
    item_kinds: frozenset[str]


@dataclass(frozen=True)
class DeletePrompt(Command):
    """Delete a prompt no agent uses."""

    prompt_id: int
