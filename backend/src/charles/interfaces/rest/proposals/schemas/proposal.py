"""Proposals schemas: options and recommendations are numbered from 1 here, from 0 in the domain."""

from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import Field

from charles.interfaces.rest.runs.schemas.run import RunOut
from charles.interfaces.rest.runs.schemas.run import run_out
from charles.interfaces.rest.schemas import UtcDatetime
from charles.modules.proposals.domain import model as domain
from charles.modules.proposals.domain.model import Proposal
from charles.modules.providers.domain.catalog import BY_KIND
from charles.modules.tasks.domain.model import Task


class ActionIn(BaseModel):
    """What Charles does itself when the option is picked alone: approve the merge request ``ref`` at ``sha``."""

    kind: Literal["approve"]
    ref: str = Field(min_length=1, max_length=domain.PROJECT_MAX)
    sha: str = Field(min_length=40, max_length=40)


class OptionIn(BaseModel):
    """An option: a short label, optionally what choosing it means (its consequence) and an action."""

    label: str = Field(min_length=1, max_length=domain.LABEL_MAX)
    detail: str | None = Field(default=None, max_length=domain.DETAIL_MAX)
    action: ActionIn | None = None


class ProposalIn(BaseModel):
    """What an agent proposes: why it needs the user, and the options (``recommended`` from 1).

    ``url``: a merge request or pull request thread (a thread proposal), or any link to show; without a thread,
    ``run_id`` is required: the proposal belongs to that run and the inbox item it works on.
    ``thread_url`` is the former name of ``url``. ``again``: what changed since the decision already taken on
    the same thread (without it, proposing there again is refused with that decision).
    """

    url: str | None = Field(default=None, max_length=domain.URL_MAX)
    thread_url: str | None = Field(default=None, max_length=domain.URL_MAX)
    title: str = Field(min_length=1, max_length=domain.TITLE_MAX)
    reason: str = Field(min_length=1, max_length=domain.REASON_MAX)
    options: list[OptionIn | str] = Field(min_length=domain.OPTIONS_MIN, max_length=domain.OPTIONS_MAX)
    recommended: int | None = Field(default=None, ge=1)
    run_id: int | None = None
    again: str | None = Field(default=None, max_length=domain.MESSAGE_MAX)


class AnswerIn(BaseModel):
    """The user's answer: an option (from 1), words, or both."""

    option: int | None = Field(default=None, ge=1)
    text: str | None = Field(default=None, max_length=domain.MESSAGE_MAX)


class ResolveIn(BaseModel):
    """Close a proposal: the agent handled it (with a summary), or the user dismissed it."""

    summary: str | None = Field(default=None, max_length=domain.MESSAGE_MAX)
    by: Literal["agent", "user"] = "agent"  # "charles" is Charles' own (``SettleProposals``), never the API


class WaitIn(BaseModel):
    """What is left belongs to someone else: who must do what."""

    on: str = Field(min_length=1, max_length=domain.ON_MAX)


class ActionOut(BaseModel):
    """The action Charles carries out when the option is picked alone."""

    kind: str
    ref: str
    sha: str


class OptionOut(BaseModel):
    """An option as shown: its label, what choosing it means and the action it carries, if any."""

    label: str
    detail: str | None
    action: ActionOut | None = None


class ProposalOut(BaseModel):
    """A proposal with its chat and the session working on the answer (``recommended`` from 1)."""

    id: int
    # The provider whose thread it is about (``"gitlab"``), or ``"run"``.
    kind: str
    # The provider's name and brand, from the thread or the inbox item (``None``: a run's own decision).
    source_name: str | None
    brand: str | None
    ref: str
    project: str
    url: str | None
    title: str
    reason: str
    options: list[OptionOut]
    recommended: int | None
    # The inbox item it belongs to, open or not: where the console files it (``None``: a run with no item).
    source: str | None
    item_kind: str | None
    status: str
    messages: list[dict[str, Any]]
    run: RunOut | None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    resolved_at: UtcDatetime | None = None


def proposal_out(row: Proposal, run: Task | None, anchor: tuple[str, str] | None) -> ProposalOut:
    """The proposal as shown, with the run it follows and the inbox item (``source``, ``kind``) it belongs to."""
    assert row.id is not None  # ruff: ignore[assert] - read from the database
    spec = BY_KIND.get(row.kind) or (BY_KIND.get(anchor[0]) if anchor else None)
    return ProposalOut(
        id=row.id,
        kind=row.kind,
        source_name=spec.name if spec else None,
        brand=spec.brand if spec else None,
        ref=row.ref,
        project=row.project,
        url=row.url,
        title=row.title,
        reason=row.reason,
        options=[OptionOut(label=o["label"], detail=o.get("detail"), action=o.get("action")) for o in row.options],
        recommended=row.recommended + 1 if row.recommended is not None else None,
        source=anchor[0] if anchor else None,
        item_kind=anchor[1] if anchor else None,
        status=row.status,
        messages=list(row.messages),
        run=run_out(run) if run is not None else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
        resolved_at=row.resolved_at,
    )
