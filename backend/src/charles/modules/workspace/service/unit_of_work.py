"""Workspace unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.workspace.domain.model import Workspace
from charles.modules.workspace.repository import WorkspaceRepository


class WorkspaceUnitOfWork(GenericSqlAlchemyUnitOfWork[Workspace, WorkspaceRepository]):
    """A transaction over the workspace."""

    repository_class = WorkspaceRepository
