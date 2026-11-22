"""Profile events."""

from dataclasses import dataclass

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class ProfileSaved(Event):
    """The profile changed: agents use it from their next answer."""

    name: str
    language: str
