"""Prompts repository: prompts with their revisions, and what the aggregate checks an edit against."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.core.repository import AbstractRepository
from charles.database.orm.tables.prompt import prompt_table
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.views import body_of
from charles.modules.prompts.views import included_by
from charles.modules.prompts.views import used_by


class PromptRepository(AbstractRepository[Prompt]):
    """Load and store prompts; also the lookups (``PromptLookups``) their edits are checked against."""

    id_not_found_message = "Prompt not found"

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[Prompt]:
        return list(self.session.scalars(select(Prompt).order_by(prompt_table.c.name)))

    def _get_by_id(self, entity_id: int) -> Prompt | None:
        return self.session.get(Prompt, entity_id)

    def _add(self, entity: Prompt) -> None:
        self.session.add(entity)

    def _delete(self, entity: Prompt) -> None:
        self.session.delete(entity)

    def get(self, prompt_id: int) -> Prompt:
        """The prompt (tracked).

        Raises:
            NotFoundError: No such prompt.
        """
        prompt = self.get_by_id(prompt_id)
        if prompt is None:
            raise NotFoundError(self.id_not_found_message)
        return prompt

    def used_by(self, prompt_id: int) -> list[str]:
        """Names of the agents that use the prompt, sorted."""
        return used_by(self.session, prompt_id)

    def release_use_for(self, use_for: str, *, keep: int | None) -> None:
        """Free the item kind from every prompt but ``keep`` (``None``: a prompt not stored yet), and flush."""
        others = select(Prompt).where(prompt_table.c.use_for == use_for, prompt_table.c.id != keep)
        for other in self.session.scalars(others):
            other.release_use_for()
        self.session.flush()

    def name_taken(self, name: str, prompt_id: int | None) -> bool:
        """Whether a prompt other than ``prompt_id`` is called ``name``."""
        query = select(prompt_table.c.id).where(prompt_table.c.name == name, prompt_table.c.id != prompt_id)
        return self.session.scalar(query) is not None

    def body_of(self, name: str) -> str | None:
        """The stored text of the prompt called ``name``, if any."""
        return body_of(self.session, name)

    def included_by(self, name: str, prompt_id: int | None) -> list[str]:
        """Names of the prompts other than ``prompt_id`` that include ``name``, sorted."""
        return included_by(self.session, name, prompt_id)


class PromptChecks:
    """The ``PromptLookups`` of one command: the repository's, and the item kinds the command carries."""

    def __init__(self, repository: PromptRepository, item_kinds: frozenset[str] = frozenset()) -> None:
        """``item_kinds``: the inbox item kinds of the provider catalog (what ``use_for`` may name)."""
        self.repository = repository
        self.item_kinds = item_kinds

    def name_taken(self, name: str, prompt_id: int | None) -> bool:
        """Whether a prompt other than ``prompt_id`` is called ``name``."""
        return self.repository.name_taken(name, prompt_id)

    def known_item_kind(self, kind: str) -> bool:
        """Whether ``kind`` is an inbox item kind of the provider catalog."""
        return kind in self.item_kinds

    def body_of(self, name: str) -> str | None:
        """The stored text of the prompt called ``name``, if any."""
        return self.repository.body_of(name)

    def included_by(self, name: str, prompt_id: int | None) -> list[str]:
        """Names of the prompts other than ``prompt_id`` that include ``name``, sorted."""
        return self.repository.included_by(name, prompt_id)
