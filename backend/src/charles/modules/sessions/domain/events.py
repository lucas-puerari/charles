"""Sessions events: what other modules react to."""

from dataclasses import dataclass

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class CharlesSessionRecorded(Event):
    """The agent session of a run Charles started is recorded: ``tasks`` links the run to it."""

    run_id: int
    session_id: int
