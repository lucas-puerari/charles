"""Tasks events: facts about runs, which other modules react to (``proposals`` follows the runs it hands work to)."""

from dataclasses import dataclass
from dataclasses import field

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class RunQueued(Event):
    """A run was queued (or kept failed) for ``proposal_id``: the proposal follows it now."""

    run_id: int
    proposal_id: int


@dataclass(frozen=True)
class RunStarted(Event):
    """The run's CLI process started in ``workdir``.

    ``session_external_id``: the CLI session it was given (``None``: its CLI takes none); ``sessions`` records it.
    """

    run_id: int | None
    cli: str | None = None
    session_external_id: str | None = None
    workdir: str | None = None
    title: str | None = None


@dataclass(frozen=True)
class RunFinished(Event):
    """The run ended: done (``ok``) or failed, including a run that could not start.

    ``proposal_id``: the proposal it continued; ``output`` goes into its chat unless ``hand_back`` is false (its
    process still runs, unfollowed: an answer would resume the session beside it). ``usage_limit``: the line in
    which its CLI said it hit a usage limit (it failed on that), else ``None``.
    """

    run_id: int | None
    ok: bool
    proposal_id: int | None = None
    output: str | None = field(default=None, repr=False)
    hand_back: bool = True
    usage_limit: str | None = None
