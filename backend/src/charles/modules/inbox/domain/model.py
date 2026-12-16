"""AttentionItem aggregate: something that needs the user (a merge request to review, a failing check, a task).

States: ``open``, ``snoozed`` (hidden until ``snooze_until``) and ``done``. ``payload["closed_by"]`` says who
closed a done item: ``source`` (the provider stopped reporting it) or ``user`` (dismissed in Charles).
A dismissed item's ``payload["missing_since"]`` tracks the first consecutive poll that omitted it.
``payload["draft"]`` is a reply an agent drafted for you, with its chat (your feedback and each draft); it lasts
while the source reports the item unchanged.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import Protocol

from charles.core.clock import as_utc
from charles.core.exceptions import DomainValidationError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.modules.inbox.domain.events import ItemClosed
from charles.modules.inbox.domain.events import ItemOpened

FINGERPRINT_MAX, TITLE_MAX = 300, 500
# A Notion comment holds at most 2000 characters: so does a reply, and its draft.
DRAFT_MAX = 2000
MAX_SNOOZE = timedelta(days=90)
DISMISSAL_GRACE = timedelta(hours=6)
OPEN, SNOOZED, DONE = "open", "snoozed", "done"


class ItemRules(Protocol):
    """Which fast actions an item offers: its provider's adapter says (``charles.integrations.registry``)."""

    def actions(self, source: str, kind: str, payload: Mapping[str, Any]) -> list[str]:
        """Fast actions of an item of ``kind`` from ``source`` in the state its payload describes."""
        ...


@dataclass(frozen=True)
class Reported:
    """One thing a provider reports as needing the user right now."""

    kind: str
    ref: str
    title: str
    url: str | None = None
    project: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


def fingerprint(provider_id: int, kind: str, ref: str) -> str:
    """Stable identity of an item: a merge request going from failing to approved is a new item."""
    return f"{provider_id}:{kind}:{ref}"[:FINGERPRINT_MAX]


def snooze_until(at: datetime, *, hours: int, until: datetime | None) -> datetime:
    """When a snooze asked at ``at`` ends: ``until``, or ``hours`` later.

    Raises:
        DomainValidationError: Not within the next 90 days.
    """
    end = until or at + timedelta(hours=hours)
    if not at < end <= at + MAX_SNOOZE:
        raise DomainValidationError("Snooze until a time in the next 90 days")
    return end


class AttentionItem(BaseAggregateRoot):
    """An inbox item, kept in sync with what its provider reports."""

    id: int | None

    def __init__(  # ruff: ignore[too-many-parameters] - one argument per column, as stored
        self,
        *,
        source: str,
        kind: str,
        fingerprint: str,
        title: str,
        first_seen_at: datetime,
        updated_at: datetime,
        provider_id: int | None = None,
        url: str | None = None,
        project: str | None = None,
        state: str = OPEN,
        snooze_until: datetime | None = None,
        payload: dict[str, Any] | None = None,
        resolved_at: datetime | None = None,
        seen_at: datetime | None = None,
    ) -> None:
        """An item as stored; use :meth:`report` for one a provider reports for the first time."""
        super().__init__()
        self.id = None
        self.provider_id = provider_id
        self.source = source
        self.kind = kind
        self.fingerprint = fingerprint
        self.title = title
        self.url = url
        self.project = project
        self.state = state
        self.snooze_until = snooze_until
        self.payload = payload if payload is not None else {}
        self.first_seen_at = first_seen_at
        self.updated_at = updated_at
        self.resolved_at = resolved_at
        self.seen_at = seen_at

    @classmethod
    def report(cls, *, provider_id: int, source: str, reported: Reported, at: datetime) -> "AttentionItem":
        """A new open item for what ``provider_id`` reports; records :class:`ItemOpened`."""
        item = cls(
            provider_id=provider_id,
            source=source,
            kind=reported.kind,
            fingerprint=fingerprint(provider_id, reported.kind, reported.ref),
            title=reported.title[:TITLE_MAX],
            url=reported.url,
            project=reported.project,
            state=OPEN,
            payload={**reported.payload, "ref": reported.ref},
            first_seen_at=at,
            updated_at=at,
        )
        item.events.append(ItemOpened(fingerprint=item.fingerprint, source=source, kind=item.kind, ref=reported.ref))
        return item

    # ------------------------------------------------------------------ reads

    @property
    def ref(self) -> object:
        """The provider's reference of the item (``group/project!iid``, ``owner/repo#12``, a page or discussion id)."""
        return self.payload.get("ref")

    def changed_at(self) -> datetime:
        """When the source last changed the item (when Charles first saw it, if the source does not say)."""
        raw = self.payload.get("updated_at")
        if isinstance(raw, str):
            try:
                return as_utc(datetime.fromisoformat(raw))
            except ValueError:
                pass
        return as_utc(self.first_seen_at)

    def is_unread(self) -> bool:
        """New, or changed at the source since you last saw it."""
        return self.seen_at is None or self.changed_at() > as_utc(self.seen_at)

    def actions(self, rules: ItemRules) -> list[str]:
        """Fast actions that make sense for the item in its current state."""
        return rules.actions(self.source, self.kind, self.payload)

    def check_action(self, action: str, rules: ItemRules) -> None:
        """Raise unless ``action`` is one of :meth:`actions`.

        Raises:
            DomainValidationError: The action does not apply to the item now.
        """
        if action not in self.actions(rules):
            raise DomainValidationError(f"{action!r} is not available for this item")

    # ---------------------------------------------------------------- changes

    def refresh(self, reported: Reported, at: datetime) -> None:
        """The provider still reports the item: take its new details.

        An item the source had closed comes back open (:class:`ItemOpened`); one you dismissed stays dismissed.
        A report clears any pending missing period, while retaining a user's dismissal.
        """
        closed_by, draft = self.payload.get("closed_by"), self.payload.get("draft")
        self.title, self.url, self.project = reported.title[:TITLE_MAX], reported.url, reported.project
        self.payload = {**reported.payload, "ref": reported.ref}
        if isinstance(draft, dict) and draft.get("for") == self.payload.get("updated_at"):
            self.payload["draft"] = draft  # the thread has not moved: the draft still answers it
        self.updated_at = at
        if self.state == DONE and closed_by == "source":
            self.state, self.resolved_at = OPEN, None  # it came back
            self.events.append(
                ItemOpened(fingerprint=self.fingerprint, source=self.source, kind=self.kind, ref=reported.ref)
            )
        elif closed_by:
            self.payload = {**self.payload, "closed_by": closed_by}  # stays dismissed

    def no_longer_reported(self, at: datetime) -> None:
        """The provider stopped reporting the item: close it, or forget that you dismissed it.

        A dismissal survives a brief gap: record the first missing poll and forget it only after
        :data:`DISMISSAL_GRACE` of consecutive absence. Source-closed items stay closed as before.
        """
        if self.state != DONE:
            self.close_at_source(at)
        elif self.payload.get("closed_by") == "user":
            missing_since = self.payload.get("missing_since")
            if missing_since is None:
                self.payload = {**self.payload, "missing_since": at.isoformat()}
            elif as_utc(at) - as_utc(datetime.fromisoformat(missing_since)) >= DISMISSAL_GRACE:
                self.payload = {k: v for k, v in self.payload.items() if k != "missing_since"} | {"closed_by": "source"}

    def close_at_source(self, at: datetime) -> None:
        """The provider no longer reports the item: it is done (:class:`ItemClosed`)."""
        self._close(at, by="source")

    def dismiss(self, at: datetime) -> None:
        """You dismissed the item: done, and it stays so while the source keeps reporting it."""
        self._close(at, by="user")

    def _close(self, at: datetime, *, by: str) -> None:
        self.state, self.resolved_at = DONE, at
        self.payload = {**self.payload, "closed_by": by}
        self.events.append(ItemClosed(item_id=self.id, fingerprint=self.fingerprint, ref=self.ref, closed_by=by))

    def snooze(self, until: datetime) -> None:
        """Hide the item until ``until`` (validated by :func:`snooze_until`)."""
        self.state, self.snooze_until = SNOOZED, until

    def unsnooze(self) -> None:
        """Bring a snoozed item back now; any other state is left as it is."""
        if self.state == SNOOZED:
            self.state, self.snooze_until = OPEN, None

    def draft_messages(self) -> list[dict[str, Any]]:
        """The chat about the draft, oldest first: your feedback (``user``) and each draft the agent saved."""
        draft = self.payload.get("draft")
        messages = draft.get("messages") if isinstance(draft, dict) else None
        return [m for m in messages if isinstance(m, dict)] if isinstance(messages, list) else []

    def _set_draft(self, **changes: object) -> None:
        """The draft with ``changes``, for the item as it is now: a change at the source drops it with its chat."""
        draft = self.payload.get("draft")
        self.payload = {
            **self.payload,
            "draft": {**(draft if isinstance(draft, dict) else {}), **changes, "for": self.payload.get("updated_at")},
        }

    def save_draft(self, text: str, run_id: int | None, at: datetime) -> None:
        """A reply an agent drafted (``run_id``): it becomes the draft and a message of its chat.

        A run that saves again replaces its own message: it revised its draft before you saw it.

        Raises:
            DomainValidationError: Blank, or longer than ``DRAFT_MAX``.
        """
        text = text.strip()
        if not text or len(text) > DRAFT_MAX:
            raise DomainValidationError(f"A draft is 1 to {DRAFT_MAX} characters")
        messages = self.draft_messages()
        if messages and messages[-1].get("role") == "agent" and messages[-1].get("run_id") == run_id:
            messages.pop()
        messages.append({"role": "agent", "text": text, "at": at.isoformat(), "run_id": run_id})
        self._set_draft(text=text, run_id=run_id, messages=messages)

    def ask_redraft(self, feedback: str, at: datetime) -> None:
        """Your feedback on the draft, for the next draft run: a message of the draft's chat.

        Raises:
            DomainValidationError: Blank, or longer than ``DRAFT_MAX``.
        """
        feedback = feedback.strip()
        if not feedback or len(feedback) > DRAFT_MAX:
            raise DomainValidationError(f"Feedback is 1 to {DRAFT_MAX} characters")
        self._set_draft(messages=[*self.draft_messages(), {"role": "user", "text": feedback, "at": at.isoformat()}])

    def mark_seen(self, at: datetime | None) -> None:
        """Seen at ``at`` (read), or never (``None``: unread)."""
        self.seen_at = at
