"""Checking provider CLIs and polling providers: the providers module's state, the inbox's items.

The CLI calls (detector, client fetch) run outside any transaction and under the provider's rate limit; their
results then go through the bus as commands, to the providers and the inbox modules (which never import each
other: this is where the two meet). ``detector`` and ``factory`` are the seams tests replace.
"""

from dataclasses import asdict
import logging

from charles.core.clock import now
from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.integrations import ratelimit
from charles.integrations.base import Detector
from charles.integrations.base import Factory
from charles.integrations.base import ProviderError
from charles.modules.inbox.domain.commands import ReconcileItems
from charles.modules.inbox.domain.model import Reported
from charles.modules.providers import views
from charles.modules.providers.domain.commands import RecordProviderStatus
from charles.modules.providers.domain.commands import RecordSyncFailure
from charles.modules.providers.domain.commands import RecordSyncSuccess

log = logging.getLogger(__name__)


def refresh_status(database: Database, bus: MessageBus, kind: str, detector: Detector, *, paced: bool = False) -> None:
    """Re-check the CLI of one provider and store the result (``paced``: wait out the rate limit)."""
    with database.session() as session:
        provider = views.find_provider(session, kind)
        config = dict(provider.config) if provider else {}
    with ratelimit.for_provider(kind, paced=paced):
        status = detector(kind, config)
    bus.handle(RecordProviderStatus(kind=kind, status=status))


def refresh_stale_status(database: Database, bus: MessageBus, detector: Detector) -> None:
    """Re-check the CLIs whose status is missing or older than the TTL."""
    at = now()
    with database.session() as session:
        stale = [p.kind for p in views.list_providers(session) if p.status_is_stale(at)]
    for kind in stale:
        refresh_status(database, bus, kind, detector, paced=True)


def sync_provider(database: Database, bus: MessageBus, kind: str, factory: Factory, *, paced: bool = False) -> int:
    """Poll one active provider and reconcile its items; returns how many are new. Errors are stored on it.

    ``paced`` (the background loop): wait out the rate limit instead of failing half way. Reconciling the
    items and stamping the provider are two transactions, in that order.
    """
    with database.session() as session:
        provider = views.find_provider(session, kind)
        if provider is None or not provider.is_active():
            return 0
        provider_id, config = provider.id, provider.runtime_config()
    try:
        with ratelimit.for_provider(kind, paced=paced):
            found = factory(kind, config).fetch()
    except ProviderError as exc:
        if exc.code == "PROVIDER_INTERRUPTED":  # not the provider's fault: the next poll retries, nothing to show
            log.info("provider %s sync interrupted: %s", kind, exc.message)
            return 0
        bus.handle(RecordSyncFailure(kind=kind, error=exc.message, at=now()))
        log.warning("provider %s sync failed: %s", kind, exc.message)
        return 0
    with database.session() as session:
        if provider_id is None or views.find_provider(session, kind) is None:  # deleted while fetching
            return 0
    at = now()
    reported = tuple(Reported(**asdict(f)) for f in found)
    created: int = bus.handle(ReconcileItems(provider_id=provider_id, source=kind, reported=reported, at=at))
    bus.handle(RecordSyncSuccess(kind=kind, at=at))
    return created


def sync_due(database: Database, bus: MessageBus, factory: Factory) -> int:
    """Sync every active provider whose poll interval has elapsed, paced by the rate limits."""
    at = now()
    with database.session() as session:
        due = [p.kind for p in views.list_providers(session) if p.is_due(at)]
    return sum(sync_provider(database, bus, kind, factory, paced=True) for kind in due)
