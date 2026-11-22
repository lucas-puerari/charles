"""Profile commands."""

from dataclasses import dataclass

from charles.core.module.domain.commands import Command


@dataclass(frozen=True)
class SaveProfile(Command):
    """Replace the profile with these values (validated by the aggregate)."""

    name: str
    language: str
