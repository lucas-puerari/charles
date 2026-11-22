"""Provider events (no handlers yet: they record what happened for whoever needs it next)."""

from dataclasses import dataclass
from datetime import datetime

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class ProviderSwitched(Event):
    """The provider was turned on or off."""

    kind: str
    enabled: bool


@dataclass(frozen=True)
class ProviderSynced(Event):
    """A poll succeeded and the inbox items of the provider are up to date."""

    kind: str
    at: datetime


@dataclass(frozen=True)
class ProviderSyncFailed(Event):
    """A poll failed; the items stay as they were."""

    kind: str
    error: str
