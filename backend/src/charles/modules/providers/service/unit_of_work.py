"""Providers unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.providers.domain.model import Provider
from charles.modules.providers.repository import ProviderRepository


class ProvidersUnitOfWork(GenericSqlAlchemyUnitOfWork[Provider, ProviderRepository]):
    """A transaction over the providers."""

    repository_class = ProviderRepository
