"""The proposals repository and views on SQLite."""

from charles.core import clock
from charles.integrations.gitlab.adapter import parse_thread
from charles.modules.proposals import views
from charles.modules.proposals.domain.model import Proposal
from charles.modules.proposals.domain.model import Subject
from charles.modules.proposals.repository import ProposalRepository
from tests.utils.proposals import URL


def test_add_list_and_delete(database):
    with database.session() as db:
        repository = ProposalRepository(db)
        subject = Subject.of(URL, "t", thread=parse_thread(URL), run=None, item=None)
        row = Proposal.open(subject, title="t", reason="r", options=[], recommended=None, task_id=None, at=clock.now())
        repository.add(row)
        db.flush()
        assert repository.get_all() == [row]
        repository.delete(row)
        db.flush()
        assert repository.get_all() == []


def test_anchors_of_no_refs(database):
    with database.session() as db:
        assert views.anchors(db, set()) == {}
