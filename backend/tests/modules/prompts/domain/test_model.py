"""Prompt aggregate: versions and revisions, restore and deletion."""

from datetime import UTC
from datetime import datetime

import pytest

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.modules.prompts.domain.events import PromptChanged
from charles.modules.prompts.domain.events import PromptDeleted
from charles.modules.prompts.domain.model import Prompt
from charles.modules.providers.domain.catalog import ITEM_KINDS

T0 = datetime(2026, 11, 1, tzinfo=UTC)
T1 = datetime(2026, 11, 2, tzinfo=UTC)


class Lookups:
    """``PromptLookups`` with fixed answers."""

    def __init__(self, *, taken: frozenset[str] = frozenset(), bodies=None, includers=None) -> None:
        self.taken = taken
        self.bodies = bodies or {}
        self.includers = includers or {}

    def name_taken(self, name: str, prompt_id: int | None) -> bool:
        return name in self.taken

    def known_item_kind(self, kind: str) -> bool:
        return kind in ITEM_KINDS

    def body_of(self, name: str) -> str | None:
        return self.bodies.get(name)

    def included_by(self, name: str, prompt_id: int | None) -> list[str]:
        return self.includers.get(name, [])


def new(name: str = "Review", body: str = "Review {{url}}", use_for: str | None = None) -> Prompt:
    prompt = Prompt.create(name=name, body=body, use_for=use_for, at=T0, lookups=Lookups())
    prompt.id = 1
    prompt.events.clear()
    return prompt


def test_create_cleans_the_input_and_records_version_one():
    prompt = Prompt.create(name=" Review ", body="Text", use_for="", at=T0, lookups=Lookups())
    assert (prompt.id, prompt.name, prompt.use_for, prompt.version) == (None, "Review", None, 1)
    assert (prompt.created_at, prompt.updated_at) == (T0, T0)
    [revision] = prompt.revisions
    assert (revision.version, revision.name, revision.body) == (1, "Review", "Text")
    assert (revision.reason, revision.created_at) == (None, T0)
    assert prompt.events == [PromptChanged(prompt_id=None, name="Review", version=1)]
    assert repr(prompt) == "<Prompt None>"


@pytest.mark.parametrize(
    ("name", "body", "use_for", "error"),
    [
        ("  ", "Text", None, DomainValidationError),
        ("Review", "  ", None, DomainValidationError),
        ("Taken", "Text", None, InvalidOperationError),
        ("Review", "Text", "nonsense", DomainValidationError),
    ],
)
def test_create_refuses_invalid_input(name, body, use_for, error):
    with pytest.raises(error):
        Prompt.create(name=name, body=body, use_for=use_for, at=T0, lookups=Lookups(taken=frozenset({"Taken"})))


def test_update_makes_a_version_only_for_a_new_name_or_text():
    prompt = new()
    same = prompt.update(name="Review", body="Review {{url}}", use_for="checks_failed", at=T1, lookups=Lookups())
    assert not same
    assert (prompt.version, prompt.use_for, prompt.updated_at, len(prompt.revisions)) == (1, "checks_failed", T1, 1)
    assert prompt.events == []
    assert prompt.update(name="Review", body="New", use_for=None, at=T1, lookups=Lookups())
    assert (prompt.version, prompt.use_for, prompt.revisions[-1].body) == (2, None, "New")
    assert prompt.events == [PromptChanged(prompt_id=1, name="Review", version=2)]


def test_restore_brings_a_version_back_as_a_new_one():
    prompt = new()
    prompt.update(name="Other", body="Two", use_for=None, at=T0, lookups=Lookups())
    prompt.restore(1, at=T1, lookups=Lookups())
    assert (prompt.version, prompt.name, prompt.body) == (3, "Review", "Review {{url}}")
    assert prompt.revisions[-1].reason == "Restored version 1"
    # Restoring the current text still records a version, dated like the save.
    prompt.restore(3, at=T1, lookups=Lookups())
    assert (prompt.version, prompt.revisions[-1].version, prompt.revisions[-1].created_at) == (4, 4, T1)
    assert [e.version for e in prompt.events if isinstance(e, PromptChanged)] == [2, 3, 4]
    with pytest.raises(NotFoundError, match="Version 9 not found"):
        prompt.restore(9, at=T1, lookups=Lookups())
    with pytest.raises(InvalidOperationError, match="already exists"):
        prompt.restore(2, at=T1, lookups=Lookups(taken=frozenset({"Other"})))


def test_release_use_for_and_delete():
    prompt = new(use_for="checks_failed")
    prompt.release_use_for()
    assert prompt.use_for is None
    with pytest.raises(InvalidOperationError, match=r"^Used by Alpha, Zed: give them another prompt first$"):
        prompt.delete(used_by=["Alpha", "Zed"])
    assert prompt.events == []
    with pytest.raises(InvalidOperationError, match=r"^Included by Reviewer: remove the includes first$"):
        prompt.delete(used_by=[], included_by=["Reviewer"])
    prompt.delete(used_by=[])
    assert prompt.events == [PromptDeleted(prompt_id=1, name="Review")]


def test_includes_are_checked_when_saved():
    shared = Lookups(bodies={"Shell": "zsh on macOS", "Loop": "{{> Review}}"})
    prompt = Prompt.create(name="Reviewer", body="{{> Shell}}\nReview.", use_for=None, at=T0, lookups=shared)
    assert prompt.body == "{{> Shell}}\nReview."
    with pytest.raises(DomainValidationError, match="no prompt is called 'Nope'"):
        Prompt.create(name="Other", body="{{> Nope}}", use_for=None, at=T0, lookups=shared)
    with pytest.raises(DomainValidationError, match="cannot include itself"):
        Prompt.create(name="Self", body="{{> Self}}", use_for=None, at=T0, lookups=shared)
    review = new()
    # Loop includes Review: Review including Loop would go round.
    with pytest.raises(DomainValidationError, match="Review > Loop > Review"):
        review.update(name="Review", body="{{> Loop}}", use_for=None, at=T1, lookups=shared)
    renamed = new()
    # Renamed: its old name no longer resolves, its new one is itself.
    with pytest.raises(DomainValidationError, match="no prompt is called 'Review'"):
        renamed.update(name="Review 2", body="{{> Review}}", use_for=None, at=T1, lookups=Lookups())


def test_a_prompt_others_include_keeps_its_name():
    prompt = new()
    used = Lookups(includers={"Review": ["Reviewer"]})
    with pytest.raises(InvalidOperationError, match=r"^Included by Reviewer as 'Review': change their includes first$"):
        prompt.update(name="Review it", body="x", use_for=None, at=T1, lookups=used)
    assert prompt.update(name="Review", body="New text", use_for=None, at=T1, lookups=used)
