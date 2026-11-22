"""Proposals event handlers through the bus, on SQLite: the runs a proposal follows."""

from charles.app.bootstrap import bootstrap
from charles.modules.tasks.domain.events import RunFinished
from charles.modules.tasks.domain.events import RunQueued
from tests.utils.proposals import get
from tests.utils.proposals import propose


def test_a_queued_run_is_followed_only_by_an_answered_proposal(database):
    pid = propose(database)
    bootstrap(database).handle(RunQueued(run_id=5, proposal_id=pid))  # still open: nobody answered it
    bootstrap(database).handle(RunQueued(run_id=5, proposal_id=999))  # gone
    assert (get(database, pid).status, get(database, pid).task_id) == ("open", None)


def test_the_end_of_a_run_whose_proposal_is_gone_changes_nothing(database):
    pid = propose(database)
    bootstrap(database).handle(RunFinished(run_id=5, ok=True, proposal_id=999, output="done"))
    bootstrap(database).handle(RunFinished(run_id=5, ok=True, proposal_id=pid, output="kept", hand_back=False))
    assert get(database, pid).messages == []
