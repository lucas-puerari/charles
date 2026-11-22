"""Prompts unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.repository import PromptRepository


class PromptsUnitOfWork(GenericSqlAlchemyUnitOfWork[Prompt, PromptRepository]):
    """A transaction over the prompts."""

    repository_class = PromptRepository
