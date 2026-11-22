"""Tasks event handlers through the bus, on SQLite: the runs answers ask for, the worktrees resolved proposals free."""

from sqlalchemy import update

from charles.app.bootstrap import bootstrap
from charles.database.orm.tables.proposal import proposal_table
from charles.modules.proposals.domain.events import ProposalAnswered
from charles.modules.proposals.domain.events import ProposalResolved
from charles.modules.proposals.domain.model import Proposal
from charles.modules.tasks.domain.model import Task
from tests.utils.proposals import propose
from tests.utils.proposals import run_row


def answered(database) -> int:
    pid = propose(database)
    with database.session() as db:
        db.execute(update(proposal_table).where(proposal_table.c.id == pid).values(status="answered"))
    return pid


def test_an_answer_run_that_cannot_be_queued_fails_and_goes_back_to_the_proposal(database, tmp_path):
    pid = answered(database)
    bootstrap(database).handle(
        ProposalAnswered(
            proposal_id=pid,
            title="Your call: t",
            prompt="do it",
            project_dir=str(tmp_path),
            cli="claude",
            model=None,
            effort=None,
            allowed_tools=("Read",),
            agent_id=None,
            source_item_id=None,
            resume_external_id="sess-1",
            worktree_path=str(tmp_path / "wt"),
            workspace_folders=(),  # no workspace set up
            docs_page=None,
        )
    )
    with database.session() as db:
        row = db.get(Proposal, pid)
        run = db.get(Task, row.task_id)
        assert (run.status, run.proposal_id, run.resume_external_id) == ("failed", pid, "sess-1")
        assert (run.worktree_path, run.allowed_tools) == (str(tmp_path / "wt"), ["Read"])
        assert row.status == "open"
        assert row.messages[-1]["text"].startswith("The session failed:\nSet up the workspace")


def test_a_worktree_another_run_works_in_stays(database, tmp_path):
    workdir = tmp_path / "wt"
    workdir.mkdir()
    origin = run_row(database, tmp_path, worktree_path=str(workdir))
    run_row(database, tmp_path, status="running", worktree_path=str(workdir))
    bootstrap(database).handle(ProposalResolved(proposal_id=1, task_id=origin))
    bootstrap(database).handle(ProposalResolved(proposal_id=1, task_id=None))
    assert workdir.is_dir()
