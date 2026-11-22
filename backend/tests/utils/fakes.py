"""Fakes shared by module tests: a unit of work that records commits instead of opening a session."""

from typing import Self

from charles.core.module.service.unit_of_work import GenericUnitOfWork


class FakeUnitOfWork[T, R](GenericUnitOfWork):  # type: ignore[type-arg]
    """Unit of work over an in-memory repository: ``committed`` counts commits, nothing is rolled back."""

    def __init__(self, repository: R) -> None:
        self.repository = repository
        self.committed = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        pass
