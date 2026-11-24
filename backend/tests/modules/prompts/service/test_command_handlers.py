"""Prompts command handlers, with an in-memory repository."""

import pytest

from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.modules.prompts.domain.commands import CreatePrompt
from charles.modules.prompts.domain.commands import DeletePrompt
from charles.modules.prompts.domain.commands import RestorePrompt
from charles.modules.prompts.domain.commands import UpdatePrompt
from charles.modules.prompts.domain.events import PromptChanged
from charles.modules.prompts.domain.events import PromptDeleted
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.service.handlers.command_handlers import create_prompt
from charles.modules.prompts.service.handlers.command_handlers import delete_prompt
from charles.modules.prompts.service.handlers.command_handlers import restore_prompt
from charles.modules.prompts.service.handlers.command_handlers import update_prompt
from charles.modules.providers.domain.catalog import ITEM_KINDS
from tests.utils.fakes import FakeUnitOfWork


class InMemoryPrompts:
    """The repository's interface over a dict; ``add`` assigns the next id, like a flush."""

    def __init__(self) -> None:
        self.seen: dict[int, Prompt] = {}
        self.stored: dict[int, Prompt] = {}
        self.users: dict[int, list[str]] = {}
        self.released: list[tuple[str, int | None]] = []

    def get(self, prompt_id: int) -> Prompt:
        if prompt_id not in self.stored:
            raise NotFoundError("Prompt not found")
        prompt = self.stored[prompt_id]
        self.seen[id(prompt)] = prompt
        return prompt

    def add(self, prompt: Prompt) -> None:
        prompt.id = len(self.stored) + 1
        self.stored[prompt.id] = prompt
        self.seen[id(prompt)] = prompt

    def delete(self, prompt: Prompt) -> None:
        assert prompt.id is not None
        del self.stored[prompt.id]

    def used_by(self, prompt_id: int) -> list[str]:
        return self.users.get(prompt_id, [])

    def release_use_for(self, use_for: str, *, keep: int | None) -> None:
        self.released.append((use_for, keep))
        for prompt in self.stored.values():
            if prompt.use_for == use_for and prompt.id != keep:
                prompt.release_use_for()

    def name_taken(self, name: str, prompt_id: int | None) -> bool:
        return any(p.name == name and p.id != prompt_id for p in self.stored.values())

    def body_of(self, name: str) -> str | None:
        return next((p.body for p in self.stored.values() if p.name == name), None)

    def included_by(self, name: str, prompt_id: int | None) -> list[str]:
        return sorted(p.name for p in self.stored.values() if p.id != prompt_id and f"{{{{> {name}}}}}" in p.body)


KINDS = frozenset(ITEM_KINDS)


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork(InMemoryPrompts())


def test_create_returns_the_id_and_takes_the_item_kind(uow):
    first = create_prompt(
        CreatePrompt(name="Fix CI", body="Fix {{url}}", use_for="checks_failed", item_kinds=KINDS),
        uow,
    )
    second = create_prompt(
        CreatePrompt(name="Fix CI my way", body="Fix it", use_for="checks_failed", item_kinds=KINDS),
        uow,
    )
    stored = uow.repository.stored
    assert (stored[first].use_for, stored[second].use_for) == (None, "checks_failed")
    assert uow.repository.released == [("checks_failed", None), ("checks_failed", None)]
    assert uow.committed == 2
    assert [e.name for e in uow.collect_new_events()] == ["Fix CI", "Fix CI my way"]


def test_create_refused_commits_nothing(uow):
    create_prompt(CreatePrompt(name="Taken", body="Text", item_kinds=KINDS), uow)
    with pytest.raises(InvalidOperationError, match="already exists"):
        create_prompt(CreatePrompt(name="Taken", body="Other", item_kinds=KINDS), uow)
    assert (len(uow.repository.stored), uow.committed) == (1, 1)


def test_update_frees_a_new_item_kind_only(uow):
    prompt_id = create_prompt(
        CreatePrompt(name="Review", body="One", use_for="review_requested", item_kinds=KINDS), uow
    )
    update_prompt(
        UpdatePrompt(
            prompt_id=prompt_id,
            name="Review",
            body="Two",
            use_for="review_requested",
            item_kinds=KINDS,
        ),
        uow,
    )
    assert uow.repository.released == [("review_requested", None)]  # already its own: nothing to free
    update_prompt(
        UpdatePrompt(
            prompt_id=prompt_id,
            name="Review",
            body="Two",
            use_for="checks_failed",
            item_kinds=KINDS,
        ),
        uow,
    )
    assert uow.repository.released[-1] == ("checks_failed", prompt_id)
    prompt = uow.repository.stored[prompt_id]
    assert (prompt.version, prompt.use_for, uow.committed) == (2, "checks_failed", 3)
    with pytest.raises(NotFoundError):
        update_prompt(UpdatePrompt(prompt_id=99, name="x", body="y", item_kinds=KINDS), uow)


def test_restore(uow):
    prompt_id = create_prompt(CreatePrompt(name="Review", body="One", item_kinds=KINDS), uow)
    update_prompt(UpdatePrompt(prompt_id=prompt_id, name="Review", body="Two", item_kinds=KINDS), uow)
    uow.collect_new_events()
    restore_prompt(RestorePrompt(prompt_id=prompt_id, version=1, item_kinds=KINDS), uow)
    assert uow.repository.stored[prompt_id].body == "One"
    assert uow.collect_new_events() == [PromptChanged(prompt_id=prompt_id, name="Review", version=3)]


def test_delete_only_what_no_agent_uses(uow):
    prompt_id = create_prompt(CreatePrompt(name="Review", body="One", item_kinds=KINDS), uow)
    uow.repository.users[prompt_id] = ["Alpha"]
    with pytest.raises(InvalidOperationError, match="Used by Alpha"):
        delete_prompt(DeletePrompt(prompt_id=prompt_id), uow)
    assert prompt_id in uow.repository.stored
    uow.repository.users.clear()
    uow.collect_new_events()
    delete_prompt(DeletePrompt(prompt_id=prompt_id), uow)
    assert uow.repository.stored == {}
    assert uow.collect_new_events() == [PromptDeleted(prompt_id=prompt_id, name="Review")]


def test_delete_nothing_another_prompt_includes(uow):
    shell = create_prompt(CreatePrompt(name="Shell", body="zsh on macOS", item_kinds=KINDS), uow)
    create_prompt(CreatePrompt(name="Reviewer", body="{{> Shell}}\nReview.", item_kinds=KINDS), uow)
    with pytest.raises(InvalidOperationError, match="Included by Reviewer"):
        delete_prompt(DeletePrompt(prompt_id=shell), uow)
    assert shell in uow.repository.stored
