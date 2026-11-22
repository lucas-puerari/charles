"""Provider command handlers, with an in-memory repository."""

from datetime import UTC
from datetime import datetime

import pytest

from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.modules.providers.domain.catalog import CATALOG
from charles.modules.providers.domain.commands import ConfigureProvider
from charles.modules.providers.domain.commands import RecordProviderStatus
from charles.modules.providers.domain.commands import RecordSyncFailure
from charles.modules.providers.domain.commands import RecordSyncSuccess
from charles.modules.providers.domain.commands import RegisterCatalogProviders
from charles.modules.providers.domain.commands import SwitchProvider
from charles.modules.providers.domain.events import ProviderSwitched
from charles.modules.providers.domain.events import ProviderSynced
from charles.modules.providers.domain.events import ProviderSyncFailed
from charles.modules.providers.domain.model import Provider
from charles.modules.providers.service.handlers import command_handlers as handlers
from tests.utils.fakes import FakeUnitOfWork

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
READY = {"installed": True, "authenticated": True}


class InMemoryProviders:
    def __init__(self, *providers: Provider) -> None:
        self.providers = list(providers)
        self.seen: dict[int, Provider] = {}

    def _track(self, provider: Provider) -> Provider:
        self.seen[id(provider)] = provider
        return provider

    def get_all(self) -> list[Provider]:
        return [self._track(p) for p in self.providers]

    def get_by_kind(self, kind: str) -> Provider | None:
        found = next((p for p in self.providers if p.kind == kind), None)
        return None if found is None else self._track(found)

    def add(self, provider: Provider) -> None:
        self.providers.append(self._track(provider))


def uow(*providers: Provider) -> FakeUnitOfWork:
    return FakeUnitOfWork(InMemoryProviders(*providers))


def test_register_adds_only_the_missing_catalog_providers():
    gitlab = Provider(kind="gitlab", created_at=AT, enabled=True)
    providers = uow(gitlab)
    handlers.register_catalog_providers(RegisterCatalogProviders(), providers)
    assert [p.kind for p in providers.repository.providers] == [s.kind for s in CATALOG]
    assert providers.repository.providers[0] is gitlab
    assert {p.enabled for p in providers.repository.providers[1:]} == {False}
    assert providers.committed == 1


def test_configure_returns_whether_the_host_changed():
    providers = uow(Provider(kind="gitlab", created_at=AT))
    assert handlers.configure_provider(ConfigureProvider("gitlab", {"host": "h"}, 60), providers) is True
    assert handlers.configure_provider(ConfigureProvider("gitlab", poll_seconds=90), providers) is False
    assert (providers.repository.providers[0].poll_seconds, providers.committed) == (90, 2)


@pytest.mark.parametrize("kind", ["jira", "notion_docs"])  # not in the catalog / no row
def test_unknown_provider_is_not_found(kind):
    providers = uow(Provider(kind="gitlab", created_at=AT))
    with pytest.raises(NotFoundError, match="Provider not found"):
        handlers.configure_provider(ConfigureProvider(kind), providers)
    with pytest.raises(NotFoundError):
        handlers.switch_provider(SwitchProvider(kind, enabled=False), providers)
    assert providers.committed == 0


def test_switch_on_only_when_ready():
    gitlab = Provider(kind="gitlab", created_at=AT)
    providers = uow(gitlab)
    with pytest.raises(InvalidOperationError, match="Install glab"):
        handlers.switch_provider(SwitchProvider("gitlab", enabled=True), providers)
    assert providers.committed == 0
    gitlab.status = READY
    handlers.switch_provider(SwitchProvider("gitlab", enabled=True), providers)
    assert (gitlab.enabled, providers.committed) == (True, 1)
    assert providers.collect_new_events() == [ProviderSwitched("gitlab", enabled=True)]


def test_records_status_and_poll_results():
    gitlab = Provider(kind="gitlab", created_at=AT)
    providers = uow(gitlab)
    handlers.record_provider_status(RecordProviderStatus("gitlab", READY), providers)
    handlers.record_sync_failure(RecordSyncFailure("gitlab", "boom", AT), providers)
    assert (gitlab.status, gitlab.last_error, gitlab.last_sync_at) == (READY, "boom", AT)
    handlers.record_sync_success(RecordSyncSuccess("gitlab", AT), providers)
    assert gitlab.last_error is None
    assert providers.committed == 3
    assert providers.collect_new_events() == [ProviderSyncFailed("gitlab", "boom"), ProviderSynced("gitlab", AT)]


def test_results_for_a_provider_that_is_gone_are_dropped():
    providers = uow()
    handlers.record_provider_status(RecordProviderStatus("gitlab", READY), providers)
    handlers.record_sync_failure(RecordSyncFailure("gitlab", "boom", AT), providers)
    handlers.record_sync_success(RecordSyncSuccess("gitlab", AT), providers)
    assert providers.committed == 0
