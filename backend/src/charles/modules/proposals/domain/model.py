"""Proposal aggregate: a decision an agent leaves to the user, as options to pick from and a chat.

An agent calls ``charles propose`` instead of deciding alone. A proposal is about either a discussion thread on
a provider (``kind`` is that provider, e.g. ``"gitlab"``: the thread URL given, parsed by the provider's adapter)
or anything else the Charles run is doing (``kind="run"``: a task, a scheduled job; it needs the run, and may
carry a link). The user answers in the console (an
option, words, or both); Charles then continues the work: it resumes the CLI session that proposed it, in the
same worktree, when it can, else it starts a new session with the proposal as context. The final message of that
run goes back into the chat, and the agent closes the proposal with ``charles proposal resolve`` once done.
An option may carry an action instead (``approve`` a merge request at a head): picked alone, Charles does it
itself and closes the proposal, with no session.

States: ``open`` (waiting for the user) -> ``answered`` (a run works on the answer) -> ``open`` again when that run
ends, or ``waiting`` when what is left belongs to someone else (a merge, a release: the run says what), until
``resolved``. A waiting one asks nothing of the user: a later run picks it up once that happened.
``key`` is what it is about, canonical: at most one active (not resolved) proposal per key (the
``ux_proposal_active_key`` index keeps it so, even for two runs proposing at once).
"""

from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePath
import re
from typing import Any

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.modules.proposals.domain.events import ProposalResolved

# One is enough: the console always adds Decline (close it, no session) after them.
OPTIONS_MIN, OPTIONS_MAX = 1, 4
LABEL_MAX, DETAIL_MAX = 300, 1000
MESSAGE_MAX = 4000
TITLE_MAX, REASON_MAX, URL_MAX = 500, 4000, 1000
PROJECT_MAX = 300
OPEN, ANSWERED, WAITING, RESOLVED = "open", "answered", "waiting", "resolved"
ACTIVE = (OPEN, ANSWERED, WAITING)
# What the user may still answer: a waiting one too (a version published, a change of mind).
ANSWERABLE = (OPEN, WAITING)
ON_MAX = 500
_LINK = re.compile(r"^https?://\S+$")
RUN = "run"
# What a close says when nobody wrote why: the user's Decline, or anyone else's close.
DECLINED, CLOSED = "Declined.", "Closed."
# An option Charles carries out itself when picked alone (no words): approving a GitLab merge request at a head.
APPROVE = "approve"
_MR_REF = re.compile(r"^[\w.-]+(/[\w.-]+)+![1-9]\d*$")
_FULL_SHA = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class Thread:
    """A provider's discussion thread, canonical: same thread, same ``key``, whatever the URL's tab or query.

    ``source``: the provider kind whose adapter parsed it. ``ref``: what it is about (``group/project!iid``).
    """

    source: str
    project: str
    ref: str
    url: str
    key: str


def one_line(value: str) -> str:
    """``value`` on one line, spaces collapsed."""
    return " ".join(value.split())


def _brief(text: str, limit: int = 300) -> str:
    """``text`` on one line, cut to ``limit`` characters."""
    flat = one_line(text)
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def clean_action(raw: Mapping[str, Any] | None) -> dict[str, str] | None:
    """``{kind, ref, sha}`` of an option's action: only ``approve`` a GitLab ``group/project!iid`` at a full sha.

    Raises:
        DomainValidationError: Another kind, or a ref or sha that is not one.
    """
    if raw is None:
        return None
    kind, ref, sha = (str(raw.get(k) or "").strip() for k in ("kind", "ref", "sha"))
    if kind != APPROVE:
        raise DomainValidationError(f"The only action an option can carry is {APPROVE!r}")
    if not _MR_REF.match(ref) or not _FULL_SHA.match(sha):
        raise DomainValidationError("Approve needs a merge request (group/project!iid) and its full head sha")
    return {"kind": kind, "ref": ref, "sha": sha}


def clean_options(options: Sequence[str | Mapping[str, Any]], recommended: int | None) -> list[dict[str, Any]]:
    """``[{label, detail}]`` from strings or mappings, plus ``action`` when one carries it.

    ``recommended`` is an index into them.

    Blank or repeated labels are refused, not dropped: dropping one would shift the recommended index.

    Raises:
        DomainValidationError: Wrong count, a blank, long or repeated label, a wrong action, or ``recommended``
            out of range.
    """
    cleaned: list[dict[str, Any]] = []
    for raw in options:
        label = raw if isinstance(raw, str) else str(raw.get("label") or "")
        detail = None if isinstance(raw, str) else raw.get("detail")
        label, detail = one_line(label), (str(detail).strip() or None) if detail is not None else None
        if not label:
            raise DomainValidationError("Every option needs a label")
        if len(label) > LABEL_MAX or (detail is not None and len(detail) > DETAIL_MAX):
            raise DomainValidationError(f"Keep a label under {LABEL_MAX} characters and its detail under {DETAIL_MAX}")
        option: dict[str, Any] = {"label": label, "detail": detail}
        if not isinstance(raw, str) and (action := clean_action(raw.get("action"))) is not None:
            option["action"] = action
        cleaned.append(option)
    if not OPTIONS_MIN <= len(cleaned) <= OPTIONS_MAX:
        raise DomainValidationError(f"Give {OPTIONS_MIN} to {OPTIONS_MAX} options")
    labels = [o["label"].casefold() for o in cleaned if o["label"]]
    if len(set(labels)) != len(labels):
        raise DomainValidationError("Give options with different labels")
    if recommended is not None and not 0 <= recommended < len(cleaned):
        raise DomainValidationError(f"The recommended option must be between 1 and {len(cleaned)}")
    return cleaned


def clean_wording(title: str, reason: str) -> tuple[str, str]:
    """The title on one line and the reason trimmed, both cut to their limits.

    Raises:
        DomainValidationError: Either is blank.
    """
    title, reason = one_line(title)[:TITLE_MAX], reason.strip()[:REASON_MAX]
    if not title or not reason:
        raise DomainValidationError("Give a title and a reason")
    return title, reason


@dataclass(frozen=True)
class Subject:
    """What a new proposal is about: a provider's thread, or a run's work (on the inbox item ``ref``, if any)."""

    kind: str
    key: str
    ref: str
    project: str
    url: str | None
    project_dir: str | None

    @classmethod
    def of(
        cls,
        url: str | None,
        title: str,
        *,
        thread: Thread | None,
        run: tuple[int, str] | None,
        item: tuple[object, str | None, str | None] | None,
    ) -> "Subject":
        """The ``thread`` of ``url`` (parsed by its provider), else the run and its item.

        ``run`` is ``(id, project_dir)``, ``item`` is ``(ref, project, url)``.

        Raises:
            DomainValidationError: A link that is neither http(s) nor short enough, or no thread and no run.
        """
        link = (url or "").strip() or None
        if thread is not None:
            return cls(thread.source, thread.key, thread.ref, thread.project, thread.url, run[1] if run else None)
        if link is not None and (_LINK.match(link) is None or len(link) > URL_MAX):
            raise DomainValidationError("Give an http(s) link, or the URL of a merge request or pull request thread")
        if run is None:
            raise DomainValidationError(
                "Give the URL of a merge request or pull request thread, or propose from a Charles run (CHARLES_RUN_ID)"
            )
        run_id, project_dir = run
        item_ref, item_project, item_url = item if item is not None else (None, None, None)
        ref = item_ref if isinstance(item_ref, str) and item_ref else f"run-{run_id}"
        project = item_project or PurePath(project_dir).name
        key = f"run:{ref}:{one_line(title).casefold()}"
        return cls(RUN, key, ref, project, link or item_url, project_dir)


@dataclass(frozen=True)
class ProposingRun:
    """The run that proposes (``charles propose`` inside a Charles run), read by the caller.

    ``proposal_id``: the proposal it continues (the user's answer it acts on). ``item``: ``(ref, project, url)``
    of the inbox item it works on.
    """

    run_id: int
    project_dir: str
    proposal_id: int | None
    item: tuple[object, str | None, str | None] | None


@dataclass(frozen=True)
class OriginRun:
    """The run a proposal follows, read by the caller when the user answers.

    ``resume_external_id``: its CLI session, when that can be resumed (its CLI can, its worktree is still there).
    """

    run_id: int
    cli: str | None
    model: str | None
    effort: str | None
    allowed_tools: tuple[str, ...]
    agent_id: int | None
    project_dir: str
    worktree_path: str | None
    resume_external_id: str | None


@dataclass(frozen=True)
class AnswerContext:
    """What answering reads outside the module, read by the caller.

    ``item_id``: the open inbox item with the proposal's ref (its row shows the session while it works).
    ``clone``: the workspace clone of the thread's project, when the answer has no other folder to work in.
    ``name`` and ``language``: who the agents work for. ``provider_tools``: the permission rules of the providers
    turned on. ``workspace_folders`` and ``docs_page``: where the run may go, and the project documentation.
    """

    origin: OriginRun | None
    item_id: int | None
    clone: str | None
    name: str
    language: str
    provider_tools: tuple[str, ...]
    workspace_folders: tuple[str, ...]
    docs_page: tuple[str, str, str] | None
    gitlab_host: str | None = None


class Proposal(BaseAggregateRoot):
    """A decision an agent left to the user, with options to pick from and the chat about it.

    ``messages`` holds only what the user typed and the agent's final answers ({role, text, at}), the same
    text that ends up in the thread: never transcript bodies. ``task_id``: the run that proposed it, then the one
    that continues it (its session and worktree are resumed).
    """

    id: int | None

    def __init__(  # ruff: ignore[too-many-parameters] - one argument per column, as stored
        self,
        *,
        kind: str,
        key: str,
        ref: str,
        project: str,
        title: str,
        reason: str,
        created_at: datetime,
        updated_at: datetime,
        url: str | None = None,
        project_dir: str | None = None,
        options: list[dict[str, Any]] | None = None,
        recommended: int | None = None,
        status: str = OPEN,
        messages: list[dict[str, Any]] | None = None,
        task_id: int | None = None,
        resolved_at: datetime | None = None,
    ) -> None:
        """A proposal as stored; use :meth:`open` for a new one."""
        super().__init__()
        self.id = None
        self.kind, self.key, self.ref, self.project = kind, key, ref, project
        self.url, self.project_dir = url, project_dir
        self.title, self.reason = title, reason
        self.options = options if options is not None else []
        self.recommended, self.status = recommended, status
        self.messages = messages if messages is not None else []
        self.task_id = task_id
        self.created_at, self.updated_at, self.resolved_at = created_at, updated_at, resolved_at

    @classmethod
    def open(  # ruff: ignore[too-many-parameters]
        cls,
        subject: Subject,
        *,
        title: str,
        reason: str,
        options: list[dict[str, Any]],
        recommended: int | None,
        task_id: int | None,
        at: datetime,
    ) -> "Proposal":
        """A new proposal waiting for the user, on ``subject``."""
        return cls(
            kind=subject.kind,
            key=subject.key,
            ref=subject.ref,
            project=subject.project[:PROJECT_MAX],
            url=subject.url,
            project_dir=subject.project_dir,
            title=title,
            reason=reason,
            options=list(options),
            recommended=recommended,
            status=OPEN,
            messages=[],
            task_id=task_id,
            created_at=at,
            updated_at=at,
        )

    # ------------------------------------------------------------------ reads

    @property
    def is_active(self) -> bool:
        """Waiting for the user, or for the run working on the answer."""
        return self.status in ACTIVE

    def continued_by(self, run_id: int) -> bool:
        """Is ``run_id`` the run working on this active proposal (proposing again without a thread asks here)?"""
        return self.is_active and self.task_id == run_id

    def decision(self) -> str:
        """What was decided, on one line: the user's last answer, then who closed it and how.

        For an agent about to ask again: the answer it would ask for is already here.
        """
        answers = [m for m in self.messages if m.get("role") == "user" and not m.get("closed")]
        closing = next((m for m in reversed(self.messages) if m.get("closed")), None)
        parts = []
        if answers:
            parts.append(f"answer: {_brief(answers[-1]['text'])}")
        if closing is not None:
            parts.append(f"closed by {closing['role']}: {_brief(closing['text'])}")
        return "; ".join(parts) or "closed with no answer"

    @property
    def answer_title(self) -> str:
        """The title of the run that acts on the answer."""
        return f"Answered: {self.title}" if self.kind == RUN else f"Answered: {self.ref} {self.title}"

    # ----------------------------------------------------------------- writes

    def revise(  # ruff: ignore[too-many-parameters]
        self,
        *,
        title: str,
        reason: str,
        options: list[dict[str, Any]],
        recommended: int | None,
        run: tuple[int, str] | None,
        url: str | None,
        at: datetime,
    ) -> None:
        """Proposed again on the same subject: new wording and options, from ``run`` ``(id, project_dir)``.

        Raises:
            InvalidOperationError: Answered, and the proposing run is not the one working on the answer.
        """
        if self.status == ANSWERED:
            if run is None or run[0] != self.task_id:
                raise InvalidOperationError("This proposal was answered and a session is working on it")
            self.status = OPEN  # the session working on the answer asks again, with new options
        elif self.status == WAITING:
            self.status = OPEN  # a new question while waiting: it is the user's turn again
        self.title, self.reason, self.options, self.recommended = title, reason, list(options), recommended
        if run is not None:
            self.task_id, self.project_dir = run
        if url:
            self.url = url
        self.updated_at = at

    def answer_message(self, *, text: str | None, option: int | None) -> str:
        """What the user answered, as it goes into the chat: the option picked, then the words.

        Raises:
            InvalidOperationError: Not waiting for an answer (already answered, maybe from another tab).
            DomainValidationError: Neither an option nor text, or an option out of range.
        """
        if self.status not in ANSWERABLE:
            raise InvalidOperationError("This proposal is not waiting for an answer")
        words = (text or "").strip()
        if option is not None and not 0 <= option < len(self.options):
            raise DomainValidationError(f"Pick an option between 1 and {len(self.options)}")
        if option is None and not words:
            raise DomainValidationError("Pick an option or write an answer")
        picked = f"Option {option + 1}: {self.options[option]['label']}" if option is not None else ""
        return "\n".join(part for part in (picked, words) if part)

    def action_of(self, *, text: str | None, option: int | None) -> dict[str, str] | None:
        """The action Charles carries out for this answer: the picked option's, when no words came with it.

        Words mean the user wants more than the option says: a session reads them instead.
        """
        if option is None or (text or "").strip() or not 0 <= option < len(self.options):
            return None
        action = self.options[option].get("action")
        return dict(action) if action else None

    def answered(self, message: str, *, option: int | None, at: datetime) -> None:
        """The user's answer goes into the chat."""
        self.say("user", message, at, option=option)

    def handed_to(self, run_id: int, at: datetime) -> None:
        """The run acting on the answer is queued: it is the one the proposal follows now."""
        self.task_id, self.status, self.updated_at = run_id, ANSWERED, at

    def run_ended(
        self, run_id: int | None, output: str | None, *, ok: bool, at: datetime, usage_limit: str | None = None
    ) -> None:
        """The run's final message goes into the chat; back to the user unless resolved meanwhile.

        ``usage_limit``: its CLI hit a usage limit, so nothing acted on the answer; the message says so
        (``usage_limit: true``), for the console to show it apart.
        """
        text = (output or "").strip() or "(no message)"
        if usage_limit:
            self.say("agent", text, at, run_id=run_id, usage_limit=True)
        else:
            self.say("agent", text if ok else f"The session failed:\n{text}", at, run_id=run_id)
        if self.status == ANSWERED:
            self.status = OPEN
        self.updated_at = at

    def wait(self, on: str, at: datetime) -> None:
        """What is left belongs to someone else (``on``: who must do what): out of the user's way until it happens.

        Raises:
            InvalidOperationError: Already resolved.
            DomainValidationError: ``on`` says nothing.
        """
        if self.status == RESOLVED:
            raise InvalidOperationError("This proposal is resolved")
        what = one_line(on)[:ON_MAX]
        if not what:
            raise DomainValidationError("Say who must do what (--on)")
        self.say("agent", f"Waiting on: {what}", at, waiting=True)
        self.status, self.updated_at = WAITING, at

    def resolve(self, *, summary: str | None, by: str, at: datetime) -> None:
        """Close it: the agent handled it, the user declined it, or Charles saw its item leave the inbox.

        The chat always ends with who closed it (``closed: true``), with ``summary`` or a default: a decline with
        no words is a decision too, and the next run must see it (see :meth:`decision`).
        """
        if self.status == RESOLVED:
            return
        text = (summary or "").strip() or (DECLINED if by == "user" else CLOSED)
        self.say(by, text, at, closed=True)
        self.status, self.resolved_at = RESOLVED, at
        self.updated_at = at
        if self.id is not None:
            self.events.append(ProposalResolved(proposal_id=self.id, task_id=self.task_id))

    def say(self, role: str, text: str, at: datetime, **extra: Any) -> None:  # ruff: ignore[any-type]
        """Add a message to the chat, cut to ``MESSAGE_MAX``.

        An agent's answer is the end of its output: its tail is kept. What the user wrote: its head.
        """
        if len(text) > MESSAGE_MAX:
            text = "…" + text[-(MESSAGE_MAX - 1) :] if role == "agent" else text[: MESSAGE_MAX - 1] + "…"
        message = {"role": role, "text": text, "at": at.isoformat(), **extra}
        self.messages = [*self.messages, message]  # a new list: JSON columns track assignment, not mutation
