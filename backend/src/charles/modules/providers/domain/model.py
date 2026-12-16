"""Provider aggregate: an external system Charles polls through its own CLI (glab, gh, ntn).

Charles never stores credentials: the CLI's existing login is used. ``status`` caches whether the CLI is
installed and logged in, as the detector last reported it.
"""

from datetime import datetime
from datetime import timedelta
from typing import Any

from charles.core.clock import as_utc
from charles.core.exceptions import InvalidOperationError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.modules.providers.domain.catalog import BY_KIND
from charles.modules.providers.domain.events import ProviderSwitched
from charles.modules.providers.domain.events import ProviderSynced
from charles.modules.providers.domain.events import ProviderSyncFailed

STATUS_TTL = timedelta(minutes=10)
DEFAULT_POLL = 300  # check every provider every 5 minutes unless changed in its card
ERROR_MAX = 500


class Provider(BaseAggregateRoot):
    """One provider of the catalog: its settings, the cached CLI status and when it was last polled."""

    id: int | None

    def __init__(  # ruff: ignore[too-many-parameters] - one argument per column, as stored
        self,
        *,
        kind: str,
        created_at: datetime,
        config: dict[str, Any] | None = None,
        status: dict[str, Any] | None = None,
        enabled: bool = False,
        poll_seconds: int = 120,
        last_sync_at: datetime | None = None,
        last_error: str | None = None,
    ) -> None:
        """A provider as stored; use :meth:`register` for a new catalog row."""
        super().__init__()
        self.id = None
        self.kind = kind
        self.config = config if config is not None else {}
        self.status = status if status is not None else {}
        self.enabled = enabled
        self.poll_seconds = poll_seconds
        self.last_sync_at = last_sync_at
        self.last_error = last_error
        self.created_at = created_at

    @classmethod
    def register(cls, kind: str, at: datetime) -> "Provider":
        """A catalog provider seen for the first time: off, never checked, polled every ``DEFAULT_POLL``."""
        return cls(kind=kind, created_at=at, poll_seconds=DEFAULT_POLL)

    # ------------------------------------------------------------------ state

    def runtime_config(self) -> dict[str, Any]:
        """Saved config plus what detection learned (the host, the user id); saved values win."""
        st = self.status or {}
        learned = {k: st[k] for k in ("host", "user_id") if st.get(k)}
        saved = {k: v for k, v in self.config.items() if v is not None and v != ""}  # ruff: ignore[compare-to-empty-string]
        return {**learned, **saved}

    def config_problem(self) -> str | None:
        """What is missing in the provider's own settings, if anything (the first unmet requirement)."""
        for requirement in BY_KIND[self.kind].requirements:
            if not all(self.config.get(key) for key in requirement.keys):
                return requirement.problem
        return None

    def workspace(self) -> str | None:
        """What the provider reads (a host, a database, a page), as named in its settings or learned at login."""
        config = self.runtime_config()
        return next((str(config[k]) for k in BY_KIND[self.kind].workspace_keys if config.get(k)), None)

    def is_ready(self) -> bool:
        """CLI installed and logged in, settings complete."""
        st = self.status or {}
        return bool(st.get("installed") and st.get("authenticated")) and self.config_problem() is None

    def is_active(self) -> bool:
        """Turned on and ready: the only providers that are polled."""
        return self.enabled and self.is_ready()

    def status_is_stale(self, at: datetime) -> bool:
        """The CLI status is missing, or older than ``STATUS_TTL`` at ``at``."""
        checked_at = (self.status or {}).get("checked_at")
        return not checked_at or datetime.fromisoformat(checked_at) + STATUS_TTL <= at

    def is_due(self, at: datetime) -> bool:
        """Active, and never polled or its poll interval has elapsed at ``at``."""
        if not self.is_active():
            return False
        return self.last_sync_at is None or as_utc(self.last_sync_at) + timedelta(seconds=self.poll_seconds) <= at

    def not_ready_reason(self) -> str:
        """Why the provider cannot be turned on: the CLI first, then its own settings."""
        st = self.status or {}
        spec = BY_KIND[self.kind]
        if not st.get("installed"):
            return f"Install {spec.cli} first ({spec.install_hint})"
        if not st.get("authenticated"):
            return f"Log in with {spec.cli} first ({spec.login_hint})"
        return str(self.config_problem())  # CLI ready, so the provider's own settings are what is missing

    # ---------------------------------------------------------------- changes

    def configure(self, *, config: dict[str, Any] | None, poll_seconds: int | None) -> bool:
        """Merge ``config`` into the settings and set the poll interval; ``None`` leaves each as it is.

        Returns:
            Whether a setting the CLI login depends on changed (the host): the CLI status must be checked again.

        Raises:
            InvalidOperationError: ``config`` has a key the provider does not take; nothing changes.
        """
        spec = BY_KIND[self.kind]
        before = {k: self.config.get(k) for k in spec.recheck_keys}
        if config is not None:
            unknown = set(config) - spec.config_keys
            if unknown:
                raise InvalidOperationError(f"Unknown settings for {self.kind}: {', '.join(sorted(unknown))}")
            self.config = {**self.config, **config}
        if poll_seconds is not None:
            self.poll_seconds = poll_seconds
        return any(self.config.get(k) != v for k, v in before.items())

    def record_status(self, status: dict[str, Any]) -> None:
        """Keep what the detector found about the CLI."""
        self.status = status

    def switch(self, *, enabled: bool) -> None:
        """Turn the provider on (only when ready) or off; either way the last error is cleared.

        Raises:
            InvalidOperationError: Turned on while not ready (see :meth:`not_ready_reason`).
        """
        if enabled and not self.is_ready():
            raise InvalidOperationError(self.not_ready_reason())
        self.enabled = enabled
        self.last_error = None
        self.events.append(ProviderSwitched(kind=self.kind, enabled=enabled))

    def sync_failed(self, error: str, at: datetime) -> None:
        """A poll failed: keep the error (bounded) and when it happened."""
        self.last_error, self.last_sync_at = error[:ERROR_MAX], at
        self.events.append(ProviderSyncFailed(kind=self.kind, error=self.last_error))

    def synced(self, at: datetime) -> None:
        """A poll succeeded and its items are reconciled."""
        self.last_error, self.last_sync_at = None, at
        self.events.append(ProviderSynced(kind=self.kind, at=at))
