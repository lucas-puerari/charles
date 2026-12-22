"""Builders for proposal tests: runs and inbox items stored directly, proposals through the bus."""

from charles.app.bootstrap import bootstrap
from charles.app.proposals import answer_context
from charles.app.proposals import proposing_run
from charles.core import clock
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.proposals.domain.commands import AnswerProposal
from charles.modules.proposals.domain.commands import Propose
from charles.modules.proposals.domain.commands import ResolveProposal
from charles.modules.proposals.domain.commands import SettleProposals
from charles.modules.proposals.domain.model import Proposal
from charles.modules.providers import views as provider_views
from charles.modules.providers.domain.model import Provider
from charles.modules.tasks.domain.model import Task
from tests.conftest import add_session

URL = "https://gitlab.example/g/app/-/merge_requests/7#note_1"
OPTIONS = ["Hard cutover, brief downtime", "Alias for one release"]


def run_row(database, project_dir, **kw):
    with database.session() as db:
        t = Task(
            title="Author",
            prompt="p",
            project_dir=str(project_dir),
            status=kw.pop("status", "done"),
            mode="auto",
            created_at=clock.now(),
            updated_at=clock.now(),
            **kw,
        )
        db.add(t)
        db.flush()
        return t.id


def item_row(database, **kw):
    """An inbox item stored directly (what a provider sync would do)."""
    base = {"source": "gitlab", "kind": "changes_requested", "title": "MR", "state": "open"}
    with database.session() as db:
        item = AttentionItem(**(base | kw), first_seen_at=clock.now(), updated_at=clock.now())
        db.add(item)
        db.flush()
        return item.id


def propose(
    database, *, url=URL, title="t", reason="r", options=OPTIONS, recommended=None, run_id=None, again=None
) -> int:
    """What ``POST /api/proposals`` does: the proposing run is read first, then the proposals module decides."""
    with database.session() as db:
        run = proposing_run(db, run_id)
    return bootstrap(database).handle(
        Propose(url=url, title=title, reason=reason, options=options, recommended=recommended, run=run, again=again)
    )


def answer(database, proposal_id, *, text=None, option=None) -> int | None:
    """The user's answer, as the route sends it; the id of the run acting on it (the one the proposal follows)."""
    with database.session() as db:
        context = answer_context(db, proposal_id)
    bootstrap(database).handle(AnswerProposal(proposal_id=proposal_id, text=text, option=option, context=context))
    with database.session() as db:
        return db.get(Proposal, proposal_id).task_id


def resolve(database, proposal_id, *, summary=None, by="agent") -> None:
    bootstrap(database).handle(ResolveProposal(proposal_id=proposal_id, summary=summary, by=by))


def settle(database) -> int:
    return bootstrap(database).handle(SettleProposals())


def get(database, proposal_id) -> Proposal | None:
    with database.session() as db:
        return db.get(Proposal, proposal_id)


def proposed_by_run(database, repo, cli_name="claude"):
    """A finished run in a kept worktree that proposed on URL; its session is resumable."""
    workdir = repo / ".charles" / "worktrees" / "run-x"
    workdir.mkdir(parents=True)
    sid = add_session(database, cli=cli_name, external_id="sess-1")
    tid = run_row(
        database, repo, cli=cli_name, session_id=sid, worktree_path=str(workdir), allowed_tools=["Bash(git:*)"]
    )
    pid = propose(database, title="Rollout", recommended=1, run_id=tid)
    return pid, tid, workdir


SHA = "0123456789abcdef0123456789abcdef01234567"
APPROVE = {"kind": "approve", "ref": "g/app!7", "sha": SHA}


def gitlab_on(database, host="gitlab.example") -> None:
    """The GitLab provider turned on and ready, its host learned at login."""
    with database.session() as db:
        row = provider_views.find_provider(db, "gitlab") or Provider(kind="gitlab", created_at=clock.now())
        row.enabled, row.status = True, {"installed": True, "authenticated": True, "host": host}
        db.add(row)
