"""Provider command handlers."""

from charles.core.clock import now
from charles.core.exceptions import NotFoundError
from charles.core.registry import command_handler
from charles.modules.providers.domain.catalog import BY_KIND
from charles.modules.providers.domain.catalog import CATALOG
from charles.modules.providers.domain.commands import ConfigureProvider
from charles.modules.providers.domain.commands import RecordProviderStatus
from charles.modules.providers.domain.commands import RecordSyncFailure
from charles.modules.providers.domain.commands import RecordSyncSuccess
from charles.modules.providers.domain.commands import RegisterCatalogProviders
from charles.modules.providers.domain.commands import SwitchProvider
from charles.modules.providers.domain.model import Provider
from charles.modules.providers.service.unit_of_work import ProvidersUnitOfWork


def _get(providers_uow: ProvidersUnitOfWork, kind: str) -> Provider:
    """The catalog provider of ``kind``.

    Raises:
        NotFoundError: Not a catalog kind, or no row for it.
    """
    provider = providers_uow.repository.get_by_kind(kind) if kind in BY_KIND else None
    if provider is None:
        raise NotFoundError("Provider not found")
    return provider


@command_handler(RegisterCatalogProviders)
def register_catalog_providers(_cmd: RegisterCatalogProviders, providers_uow: ProvidersUnitOfWork) -> None:
    """One row per catalog provider (off until you turn it on)."""
    with providers_uow:
        have = {p.kind for p in providers_uow.repository.get_all()}
        for spec in CATALOG:
            if spec.kind not in have:
                providers_uow.repository.add(Provider.register(spec.kind, now()))
        providers_uow.commit()


@command_handler(ConfigureProvider)
def configure_provider(cmd: ConfigureProvider, providers_uow: ProvidersUnitOfWork) -> bool:
    """Change the settings and the poll interval; returns whether the GitLab host changed."""
    with providers_uow:
        provider = _get(providers_uow, cmd.kind)
        host_changed = provider.configure(config=cmd.config, poll_seconds=cmd.poll_seconds)
        providers_uow.commit()
        return host_changed


@command_handler(SwitchProvider)
def switch_provider(cmd: SwitchProvider, providers_uow: ProvidersUnitOfWork) -> None:
    """Turn the provider on or off."""
    with providers_uow:
        _get(providers_uow, cmd.kind).switch(enabled=cmd.enabled)
        providers_uow.commit()


@command_handler(RecordProviderStatus)
def record_provider_status(cmd: RecordProviderStatus, providers_uow: ProvidersUnitOfWork) -> None:
    """Store the CLI status; a provider deleted meanwhile is left alone."""
    with providers_uow:
        provider = providers_uow.repository.get_by_kind(cmd.kind)
        if provider is not None:
            provider.record_status(cmd.status)
            providers_uow.commit()


@command_handler(RecordSyncFailure)
def record_sync_failure(cmd: RecordSyncFailure, providers_uow: ProvidersUnitOfWork) -> None:
    """Store the error of a failed poll; a provider deleted meanwhile is left alone."""
    with providers_uow:
        provider = providers_uow.repository.get_by_kind(cmd.kind)
        if provider is not None:
            provider.sync_failed(cmd.error, cmd.at)
            providers_uow.commit()


@command_handler(RecordSyncSuccess)
def record_sync_success(cmd: RecordSyncSuccess, providers_uow: ProvidersUnitOfWork) -> None:
    """Mark the provider polled; a provider deleted meanwhile is left alone."""
    with providers_uow:
        provider = providers_uow.repository.get_by_kind(cmd.kind)
        if provider is not None:
            provider.synced(cmd.at)
            providers_uow.commit()
