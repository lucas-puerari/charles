"""Provider commands. Calls to the CLIs happen outside them (see ``service/sync.py``): they carry the results."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from charles.core.module.domain.commands import Command


@dataclass(frozen=True)
class RegisterCatalogProviders(Command):
    """Add a row, turned off, for every catalog provider that has none."""


@dataclass(frozen=True)
class ConfigureProvider(Command):
    """Merge settings and set the poll interval (``None``: unchanged). Returns whether the GitLab host changed."""

    kind: str
    config: dict[str, Any] | None = None
    poll_seconds: int | None = None


@dataclass(frozen=True)
class SwitchProvider(Command):
    """Turn a provider on (only when its CLI and settings are ready) or off."""

    kind: str
    enabled: bool


@dataclass(frozen=True)
class RecordProviderStatus(Command):
    """Keep what the detector found about the provider's CLI (ignored if the provider is gone)."""

    kind: str
    status: dict[str, Any]


@dataclass(frozen=True)
class RecordSyncFailure(Command):
    """A poll failed with ``error`` at ``at`` (ignored if the provider is gone)."""

    kind: str
    error: str
    at: datetime


@dataclass(frozen=True)
class RecordSyncSuccess(Command):
    """A poll succeeded at ``at`` and its items are reconciled (ignored if the provider is gone)."""

    kind: str
    at: datetime
