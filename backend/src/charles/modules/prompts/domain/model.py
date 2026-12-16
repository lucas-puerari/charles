"""Prompt aggregate: a named prompt and its revisions, one per version.

Every change of name or text is a new version, kept as a revision with its reason, so any edit can be traced
and undone. Runs record the version they started from.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.core.module.domain.model import BaseModel
from charles.modules.prompts.domain.events import PromptChanged
from charles.modules.prompts.domain.events import PromptDeleted
from charles.modules.prompts.domain.includes import expand


class PromptLookups(Protocol):
    """What the aggregate needs to know about other prompts (the repository provides it)."""

    def name_taken(self, name: str, prompt_id: int | None) -> bool:
        """Whether a prompt other than ``prompt_id`` is called ``name``."""
        ...

    def known_item_kind(self, kind: str) -> bool:
        """Whether ``kind`` is an inbox item kind of the provider catalog."""
        ...

    def body_of(self, name: str) -> str | None:
        """The stored text of the prompt called ``name``, if any."""
        ...

    def included_by(self, name: str, prompt_id: int | None) -> list[str]:
        """Names of the prompts other than ``prompt_id`` that include ``name`` (``{{> name}}``), sorted."""
        ...


@dataclass(frozen=True)
class _Edit:
    """An edit that passed the checks, with its values cleaned."""

    name: str
    body: str
    use_for: str | None


class PromptRevision(BaseModel):
    """One version of a prompt: its name and text then, and why (append-only).

    ``reason``: why this version exists (a restored one says which version it brings back), or ``None``.
    """

    id: int | None

    def __init__(self, *, version: int, name: str, body: str, reason: str | None, created_at: datetime) -> None:
        """A revision as recorded."""
        self.id = None
        self.version = version
        self.name = name
        self.body = body
        self.reason = reason
        self.created_at = created_at


class Prompt(BaseAggregateRoot):
    """A named prompt, for agents and for sessions started from inbox items.

    The agents that use it get it before every run; one per inbox item kind (``use_for``) gives the
    instructions of a session started from such an item. ``version`` is bumped when the name or text
    changes, and each version is kept in ``revisions``.
    """

    id: int | None
    revisions: list[PromptRevision]

    def __init__(  # ruff: ignore[too-many-parameters]
        self,
        name: str,
        body: str,
        *,
        use_for: str | None = None,
        version: int = 1,
        created_at: datetime,
        updated_at: datetime,
    ) -> None:
        """A prompt as stored, without revisions; use :meth:`create` for input to validate."""
        super().__init__()
        self.id = None
        self.name = name
        self.body = body
        self.use_for = use_for
        self.version = version
        self.created_at = created_at
        self.updated_at = updated_at
        self.revisions = []

    @classmethod
    def create(cls, *, name: str, body: str, use_for: str | None, at: datetime, lookups: PromptLookups) -> "Prompt":
        """A new prompt at version 1, with its first revision, if the checks of :meth:`update` pass."""
        edit = _check(None, name=name, body=body, use_for=use_for, lookups=lookups)
        prompt = cls(edit.name, edit.body, use_for=edit.use_for, created_at=at, updated_at=at)
        prompt._new_version(edit.name, edit.body, reason=None, at=at)
        return prompt

    def update(  # ruff: ignore[too-many-parameters]
        self,
        *,
        name: str,
        body: str,
        use_for: str | None,
        at: datetime,
        lookups: PromptLookups,
        reason: str | None = None,
    ) -> bool:
        """Replace the prompt; a new name or text makes a new version. Returns whether it did.

        Blank name or text, an unknown item kind or an include that does not expand: ``DomainValidationError``.
        Another prompt with that name, or a new name while other prompts include the old one:
        ``InvalidOperationError``. Nothing changes on an error.
        """
        edit = _check(self, name=name, body=body, use_for=use_for, lookups=lookups)
        changed = (edit.name, edit.body) != (self.name, self.body)
        self.name, self.body, self.use_for, self.updated_at = edit.name, edit.body, edit.use_for, at
        if changed:
            self.version += 1
            self._new_version(edit.name, edit.body, reason=reason, at=at)
        return changed

    def restore(self, version: int, *, at: datetime, lookups: PromptLookups) -> None:
        """Bring back the name and text of ``version`` as a new version (history is never rewritten).

        Raises:
            NotFoundError: No such version.
        """
        revision = next((r for r in self.revisions if r.version == version), None)
        if revision is None:
            raise NotFoundError(f"Version {version} not found")
        reason = f"Restored version {version}"
        changed = self.update(
            name=revision.name, body=revision.body, use_for=self.use_for, at=at, lookups=lookups, reason=reason
        )
        if not changed:
            self.version += 1
            self._new_version(self.name, self.body, reason=reason, at=self.updated_at)

    def release_use_for(self) -> None:
        """Stop giving the instructions of an item kind (another prompt took it)."""
        self.use_for = None

    def delete(self, *, used_by: Sequence[str], included_by: Sequence[str] = ()) -> None:
        """Record the deletion of a prompt no agent uses and no prompt includes.

        Raises:
            InvalidOperationError: Agents use it, or prompts include it.
        """
        if used_by:
            raise InvalidOperationError(f"Used by {', '.join(used_by)}: give them another prompt first")
        if included_by:
            raise InvalidOperationError(f"Included by {', '.join(included_by)}: remove the includes first")
        self.events.append(PromptDeleted(prompt_id=self.id, name=self.name))

    def _new_version(self, name: str, body: str, *, reason: str | None, at: datetime) -> None:
        self.revisions.append(PromptRevision(version=self.version, name=name, body=body, reason=reason, created_at=at))
        self.events.append(PromptChanged(prompt_id=self.id, name=name, version=self.version))


def _check(current: Prompt | None, *, name: str, body: str, use_for: str | None, lookups: PromptLookups) -> _Edit:
    """The edit with its values cleaned, if it may be made to ``current`` (``None``: a new prompt).

    Raises:
        DomainValidationError: Blank name or text, an unknown item kind, or an include that does not expand.
        InvalidOperationError: Another prompt has that name, or prompts include the old name of a renamed one.
    """
    name = name.strip()
    if not name or not body.strip():
        raise DomainValidationError("Name and text cannot be blank")
    if lookups.name_taken(name, None if current is None else current.id):
        raise InvalidOperationError(f"A prompt called {name!r} already exists")
    use_for = use_for or None
    if use_for is not None and not lookups.known_item_kind(use_for):
        raise DomainValidationError(f"Unknown item kind {use_for!r}")
    if current is not None and name != current.name and (users := lookups.included_by(current.name, current.id)):
        raise InvalidOperationError(f"Included by {', '.join(users)} as {current.name!r}: change their includes first")
    old = None if current is None else current.name

    def body_of(other: str) -> str | None:
        """What an include of ``other`` expands to once this edit is saved (``name`` itself: a cycle, caught first)."""
        return None if other == old else lookups.body_of(other)

    expand(body, body_of, _chain=(name,))
    return _Edit(name=name, body=body, use_for=use_for)
