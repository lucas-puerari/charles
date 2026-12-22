"""Proposals commands. What the user and the agent write stays out of ``repr``: the bus logs commands."""

from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from typing import Any

from charles.core.module.domain.commands import Command
from charles.modules.proposals.domain.model import AnswerContext
from charles.modules.proposals.domain.model import ProposingRun


@dataclass(frozen=True)
class Propose(Command):
    """Leave a decision to the user (``charles propose``); proposing again on the same subject updates it.

    ``url``: a GitLab merge request thread, or any link to show; without a thread, ``run`` is required (the
    proposing run, read by the caller).
    ``recommended`` is an index into ``options``. ``again``: what changed since the decision already taken on
    the same thread, required to ask it again. Returns the proposal's id.
    """

    url: str | None
    title: str
    reason: str = field(repr=False)
    options: Sequence[str | Mapping[str, Any]] = field(repr=False)
    recommended: int | None = None
    run: ProposingRun | None = None
    again: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class AnswerProposal(Command):
    """The user's answer: an option (an index), words, or both; ``tasks`` queues the run acting on it.

    ``context``: what answering reads outside the module, read by the caller.
    """

    proposal_id: int
    text: str | None = field(repr=False)
    option: int | None
    context: AnswerContext = field(repr=False)


@dataclass(frozen=True)
class ResolveProposal(Command):
    """Close a proposal (``by`` the agent or the user) and free the worktree it kept for a resume."""

    proposal_id: int
    summary: str | None = field(repr=False)
    by: str


@dataclass(frozen=True)
class WaitProposal(Command):
    """What is left belongs to someone else (``on``: who must do what): out of the user's way until it happens."""

    proposal_id: int
    on: str = field(repr=False)


@dataclass(frozen=True)
class SettleProposals(Command):
    """Close the proposals waiting for the user whose inbox items all left it; returns how many closed."""
