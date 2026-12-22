"""Proposals command handlers through the bus, on SQLite (runs, inbox items, folders and git are real)."""

import pytest
from sqlalchemy import update

from charles.app.bootstrap import bootstrap
from charles.app.proposals import _resumable
from charles.core import clock
from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.proposal import proposal_table
from charles.integrations.agent_cli import launcher
from charles.integrations.agent_cli import rules as cli_rules
from charles.integrations.base import ProviderError
from charles.integrations.git import worktree
from charles.integrations.gitlab import actions as gitlab_actions
from charles.integrations.gitlab.adapter import parse_thread
from charles.modules.agents.domain.model import Agent
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.profile.domain.commands import SaveProfile
from charles.modules.proposals import views
from charles.modules.proposals.domain.commands import WaitProposal
from charles.modules.proposals.domain.model import Proposal
from charles.modules.proposals.domain.model import Subject
from charles.modules.proposals.repository import ProposalRepository
from charles.modules.tasks.domain.events import RunFinished
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.repository import TaskRepository
from tests.conftest import add_session
from tests.conftest import allow_workspace
from tests.modules.agents.test_repository import make_prompt
from tests.utils.proposals import APPROVE
from tests.utils.proposals import OPTIONS
from tests.utils.proposals import SHA
from tests.utils.proposals import URL
from tests.utils.proposals import answer
from tests.utils.proposals import get
from tests.utils.proposals import gitlab_on
from tests.utils.proposals import item_row
from tests.utils.proposals import propose
from tests.utils.proposals import proposed_by_run
from tests.utils.proposals import resolve
from tests.utils.proposals import run_row
from tests.utils.proposals import settle
from tests.utils.runs import git_repo


@pytest.fixture
def repo(tmp_path, database):
    allow_workspace(database, tmp_path)
    return git_repo(tmp_path / "app")


class TestPropose:
    def test_propose_validates_and_updates_the_active_one(self, database):
        with pytest.raises(DomainValidationError, match="1 to 4"):
            propose(database, options=["A", "B", "C", "D", "E"])
        with pytest.raises(DomainValidationError, match="between 1 and 2"):
            propose(database, recommended=2)
        with pytest.raises(NotFoundError):
            propose(database, run_id=999)
        with pytest.raises(DomainValidationError, match="from a Charles run"):
            propose(database, url=None)
        with pytest.raises(DomainValidationError, match="http"):
            propose(database, url="javascript:alert(1)")
        with pytest.raises(DomainValidationError, match="title and a reason"):
            propose(database, title=" ")
        first = propose(database, recommended=1)
        diff_tab = URL.replace("/7#", "/7/diffs#")
        again_id = propose(database, url=diff_tab, title="t2", reason="r2", options=[*OPTIONS, "Third"])
        assert again_id == first  # same thread from another tab: the same proposal
        again = get(database, again_id)
        assert (again.title, again.recommended, len(again.options)) == ("t2", None, 3)
        assert (again.kind, again.ref, again.url) == ("gitlab", "g/app!7", URL)
        assert again.options[2] == {"label": "Third", "detail": None}
        with database.session() as db:
            assert views.get_proposal(db, first).title == "t2"
            with pytest.raises(NotFoundError):
                views.get_proposal(db, 999)

    def test_one_active_proposal_per_subject_even_when_created_at_once(self, database):
        first = propose(database)
        with database.session() as db:
            # What a concurrent insert finds: the unique index refuses a second active row on the key.
            twin = Proposal.open(
                Subject.of(URL, "t", thread=parse_thread(URL), run=None, item=None),
                title="t",
                reason="r",
                options=[],
                recommended=None,
                task_id=None,
                at=clock.now(),
            )
            assert ProposalRepository(db).add_unique(twin) is False
            assert [p.id for p in views.active(db)] == [first]

    def test_resolve_and_list(self, database):
        pid = propose(database)
        with database.session() as db:
            assert [p.id for p in views.active(db)] == [pid]
        resolve(database, pid, summary="  Fixed in abc  ", by="agent")
        resolve(database, pid, summary="ignored", by="user")
        row = get(database, pid)
        assert row.messages[-1]["text"] == "Fixed in abc"
        assert row.status == "resolved"
        with database.session() as db:
            assert views.active(db) == []
            assert [p.id for p in views.closed(db, ref="g/app!7")] == [pid]
            assert [p.id for p in views.closed(db, project="G/APP")] == [pid]
            assert views.closed(db, ref="g/app!8") == []
        with pytest.raises(NotFoundError):
            resolve(database, 999)

    def test_a_decided_thread_is_not_asked_again_unless_something_changed(self, database):
        pid = propose(database, title="Rollout")
        with database.session() as db:
            row = ProposalRepository(db).get_by_id(pid)
            row.answered("Option 2: Alias for one release", option=1, at=clock.now())
            db.commit()
        resolve(database, pid, summary=None, by="user")  # declined with no words: still a decision
        with pytest.raises(InvalidOperationError, match=r"proposal 1 \(Rollout\).*Alias for one release.*--again"):
            propose(database, title="Rollout, asked differently")
        with database.session() as db:
            assert views.active(db) == []  # nothing was created
        again = propose(database, title="Rollout v2", again="  the reviewer\n replied with a new constraint ")
        row = get(database, again)
        assert row.reason.startswith(f"**Asked again** after proposal {pid} (answer: Option 2")
        assert "because: the reviewer replied with a new constraint\n\nr" in row.reason
        resolve(database, again, summary="done", by="agent")
        with pytest.raises(InvalidOperationError, match=rf"proposal {again} \(Rollout v2\): closed by agent: done"):
            propose(database)  # the last decision on the thread is the one quoted
        assert propose(database, url=URL.replace("note_1", "note_2")) > again  # another thread: a new question

    def test_a_runs_own_proposals_may_ask_again(self, database, tmp_path):
        tid = run_row(database, tmp_path)
        first = propose(database, url=None, run_id=tid, title="Approve app!7 @ abc?")
        resolve(database, first, summary=None, by="user")
        assert propose(database, url=None, run_id=tid, title="Approve app!7 @ abc?") != first


class TestRunEnd:
    def test_a_run_without_proposal_changes_no_proposal(self, database, tmp_path):
        tid = run_row(database, tmp_path)
        pid = propose(database)
        bootstrap(database).handle(RunFinished(run_id=tid, ok=True, output="out"))
        assert get(database, pid).messages == []
        with database.session() as db:
            assert TaskRepository(db).workdir_in_use(str(tmp_path)) is False


class TestAnswer:
    def test_answer_resumes_the_session_in_its_worktree(self, database, repo):
        pid, tid, workdir = proposed_by_run(database, repo)
        item_row(database, fingerprint="f", payload={"ref": "g/app!7"})
        item_row(database, kind="checks_failed", fingerprint="g", title="Other", payload={"ref": "g/app!8"})
        with database.session() as db:
            assert TaskRepository(db).workdir_in_use(str(workdir)) is True
        run_id = answer(database, pid, text="but only for two weeks", option=1)
        with database.session() as db:
            row = db.get(Proposal, pid)
            run = db.get(Task, row.task_id)
            assert run.id == run_id
            assert row.status == "answered"
            assert row.messages[-1]["text"] == "Option 2: Alias for one release\nbut only for two weeks"
            assert (run.resume_external_id, run.worktree_path, run.proposal_id) == ("sess-1", str(workdir), pid)
            assert run.allowed_tools == ["Bash(git:*)"]
            assert db.get(AttentionItem, run.source_item_id).payload["ref"] == "g/app!7"
            assert f"charles proposal resolve {pid}" in run.prompt
            assert "Picking an option is" in run.prompt  # the pick is the go-ahead: no asking for it again
            assert "Never hand the same choice back" in run.prompt
            assert f"charles proposal wait {pid} --on" in run.prompt  # a wait on others leaves your queue
            assert "Options:" not in run.prompt  # the resumed session already has the context
        with pytest.raises(InvalidOperationError, match="not waiting"):
            answer(database, pid, text="again")
        # The session working on the answer may ask again with new options; another run may not.
        with pytest.raises(InvalidOperationError, match="session is working"):
            propose(database, run_id=tid)
        again = propose(database, run_id=run_id)
        assert get(database, again).status == "open"

    def test_answer_validation(self, database, repo):
        pid, _tid, _workdir = proposed_by_run(database, repo)
        with pytest.raises(DomainValidationError, match="Pick an option or write"):
            answer(database, pid, text="  ")
        with pytest.raises(DomainValidationError, match="between 1 and 2"):
            answer(database, pid, option=5)
        with pytest.raises(NotFoundError):
            answer(database, 999, text="ok")

    def test_new_session_with_context_when_it_cannot_resume(self, database, repo, monkeypatch):
        monkeypatch.delitem(launcher.RESUME_TEMPLATES, "opencode")  # a CLI that cannot resume a session
        pid, tid, workdir = proposed_by_run(database, repo, cli_name="opencode")
        run_id = answer(database, pid, text="go with 1")
        with database.session() as db:
            run = db.get(Task, run_id)
            assert (run.cli, run.resume_external_id, run.worktree_path) == ("opencode", None, None)
            assert "Options:\n1. Hard cutover, brief downtime\n2. Alias for one release (recommended)" in run.prompt
            assert "- user: go with 1" in run.prompt
        # claude, but its worktree is gone: a new session too.
        workdir.rmdir()
        with database.session() as db:
            db.get(Task, tid).cli = "claude"
            assert _resumable(db, db.get(Task, tid)) is None
            db.get(Task, tid).worktree_path = None
            assert _resumable(db, db.get(Task, tid)) is None
            db.get(Task, tid).session_id = None
            assert _resumable(db, db.get(Task, tid)) is None

    def test_an_agent_moved_to_another_cli_answers_there_in_a_new_session(self, database, repo):
        pid, tid, _workdir = proposed_by_run(database, repo, cli_name="pi")
        now, prompt_id = clock.now(), make_prompt(database)
        with database.session() as db:
            agent = Agent(
                name="Author",
                cli="claude",
                prompt_id=prompt_id,
                model="opus",
                effort="high",
                allowed_tools=["Bash(gh:*)"],
                created_at=now,
                updated_at=now,
            )
            db.add(agent)
            db.flush()
            db.get(Task, tid).agent_id = agent.id
        run_id = answer(database, pid, text="go with 1")
        with database.session() as db:
            run = db.get(Task, run_id)
            assert (run.cli, run.model, run.effort, run.agent_id) == ("claude", "opus", "high", agent.id)
            assert (run.resume_external_id, run.worktree_path, run.project_dir) == (None, None, str(repo))
            assert run.allowed_tools == ["Bash(gh:*)"]
            assert "Options:" in run.prompt  # a new session: the prompt carries the context

    def test_an_agent_on_the_same_cli_resumes_the_session(self, database, repo):
        pid, tid, workdir = proposed_by_run(database, repo)
        now, prompt_id = clock.now(), make_prompt(database)
        with database.session() as db:
            agent = Agent(name="Same", cli="claude", prompt_id=prompt_id, created_at=now, updated_at=now)
            db.add(agent)
            db.flush()
            db.get(Task, tid).agent_id = agent.id
        run_id = answer(database, pid, text="go with 1")
        with database.session() as db:
            assert (db.get(Task, run_id).resume_external_id, db.get(Task, run_id).worktree_path) == (
                "sess-1",
                str(workdir),
            )

    def test_a_usage_limit_goes_back_to_the_chat_flagged(self, database, repo):
        pid, _tid, _workdir = proposed_by_run(database, repo)
        run_id = answer(database, pid, text="go with 1")
        line = "You've hit your limit · resets 3pm"
        bootstrap(database).handle(RunFinished(run_id=run_id, ok=False, proposal_id=pid, output=line, usage_limit=line))
        row = get(database, pid)
        assert row.status == "open"
        assert (row.messages[-1]["text"], row.messages[-1]["usage_limit"]) == (line, True)

    def test_without_a_run_uses_the_workspace_clone(self, database, tmp_path):
        allow_workspace(database, tmp_path)
        clone = git_repo(tmp_path / "app")
        (clone / ".git" / "config").write_text('[remote "origin"]\n\turl = git@gitlab.example:g/app.git\n')
        pid = propose(database)
        with database.session() as db:
            run = db.get(Task, answer(database, pid, text="ok", option=0))
            assert (run.cli, run.project_dir, run.source_item_id) == ("claude", str(clone), None)
            assert run.allowed_tools == list(cli_rules.INBOX_RUN_TOOLS)
        other = propose(database, url=URL.replace("g/app", "g/none"))
        with pytest.raises(InvalidOperationError, match="No clone of g/none"):
            answer(database, other, text="ok")


def notion_item(database, **over):
    return item_row(
        database,
        **{
            "source": "notion",
            "kind": "notion_task",
            "fingerprint": "n",
            "title": "Write the rollout plan",
            "url": "https://www.notion.so/page-1",
            "project": "Ops",
            "payload": {"ref": "notion:page-1"},
        }
        | over,
    )


class TestRunProposals:
    def test_a_run_proposes_on_the_item_it_works_on(self, database, repo):
        item_id = notion_item(database)
        tid = run_row(database, repo, cli="opencode", source_item_id=item_id)
        bootstrap(database).handle(SaveProfile(name="Lucas", language="Italian"))
        pid = propose(database, url=None, title="Which  format?", run_id=tid)
        row = get(database, pid)
        assert (row.kind, row.ref, row.project) == ("run", "notion:page-1", "Ops")
        assert (row.url, row.project_dir, row.key) == (
            "https://www.notion.so/page-1",
            str(repo),
            "run:notion:page-1:which format?",
        )
        same = propose(database, url=None, title="which format?", reason="r2", run_id=tid)
        assert same == pid  # same item, same question: one proposal
        other = propose(database, url=None, title="Deadline?", run_id=tid)
        assert other != pid
        with database.session() as db:
            run = db.get(Task, answer(database, pid, text="markdown", option=0))
            assert run.title == "Answered: which format?"  # the latest wording
            assert run.source_item_id == item_id  # the task's row shows the session while it works
            assert "Lucas answered your proposal" in run.prompt
            assert "in Italian" in run.prompt
            assert "from Lucas" in run.prompt
            assert "Context: notion:page-1 in Ops." in run.prompt
            assert "continuing the work you were doing" in run.prompt
            assert "`charles propose` (no URL)" in run.prompt
        # The session acting on the answer asks again without a URL: the same proposal, open again.
        again = get(database, propose(database, url=None, title="Format, again", run_id=run.id))
        assert (again.id, again.status, again.title) == (pid, "open", "Format, again")

    def test_a_run_without_item_and_with_a_link(self, database, repo):
        tid = run_row(database, repo)
        row = get(database, propose(database, url="https://docs.example/plan", run_id=tid))
        assert (row.kind, row.ref, row.project, row.url) == (
            "run",
            f"run-{tid}",
            "app",
            "https://docs.example/plan",
        )

    def test_answer_when_the_run_is_gone_uses_the_folder_it_worked_in(self, database, repo):
        tid = run_row(database, repo)
        pid = propose(database, url=None, run_id=tid)
        with database.session() as db:
            db.delete(db.get(Task, tid))
        assert get(database, pid).task_id is None
        with database.session() as db:
            run = db.get(Task, answer(database, pid, option=1))
            assert run.project_dir == str(repo)
            assert "Option 2: Alias for one release" in run.prompt
        with database.session() as db:
            row = db.get(Proposal, pid)
            row.status, row.task_id, row.project_dir = "open", None, None
            before = len(row.messages)
        with pytest.raises(InvalidOperationError, match="is gone"):
            answer(database, pid, text="ok")
        row = get(database, pid)
        assert (row.status, len(row.messages)) == ("open", before)  # refused: nothing written


class TestSettle:
    def test_decisions_on_items_that_left_the_inbox_close_themselves(self, database, repo):
        def mr(ref, state, fp):
            item_row(database, fingerprint=fp, state=state, payload={"ref": ref})

        mr("g/app!7", "done", "a")  # merged: every item of it is done
        mr("g/app!8", "done", "b")
        mr("g/app!8", "open", "c")  # still has an open item
        mr("g/app!9", "done", "d")
        mr("g/app!9", "snoozed", "e")
        mr("g/app!10", "done", "f")
        workdir = repo / ".charles" / "worktrees" / "run-1"
        worktree._git("worktree", "add", str(workdir), "-b", worktree.run_branch(1), cwd=str(repo))
        sid = add_session(database, cli="claude", external_id="sess-1")
        tid = run_row(database, repo, cli="claude", session_id=sid, worktree_path=str(workdir))
        lone = run_row(database, repo)
        merged = propose(database, run_id=tid)
        ids = [propose(database, url=URL.replace("/7#", f"/{n}#")) for n in (8, 9, 10)]
        working = ids[2]
        with database.session() as db:
            db.get(Proposal, working).status = "answered"  # a session is on it: settled after it ends
        own = propose(database, url=None, run_id=lone)
        parked = propose(database, url=URL.replace("/7#", "/11#"))
        item_row(database, fingerprint="g", state="done", payload={"ref": "g/app!11"})
        bootstrap(database).handle(WaitProposal(proposal_id=parked, on="merge of g/lib!3"))
        assert get(database, parked).status == "waiting"
        assert settle(database) == 2  # a waiting one closes with its item too
        with database.session() as db:
            row = db.get(Proposal, merged)
            assert row.status == "resolved"
            assert row.messages[-1]["role"] == "charles"
            assert "g/app!7 left the inbox" in row.messages[-1]["text"]
            assert [db.get(Proposal, i).status for i in (*ids, own, parked)] == [
                "open",
                "open",
                "answered",
                "open",
                "resolved",
            ]
        assert not workdir.exists()  # the worktree kept for a resume is freed
        assert settle(database) == 0

    def test_nothing_to_settle(self, database):
        assert settle(database) == 0


class TestRaces:
    def test_a_concurrent_proposal_on_the_same_subject_is_updated_instead(self, database, monkeypatch):
        first = propose(database)
        real, calls = ProposalRepository.active_on, []

        def late(self, key):  # the first look misses the row another run is inserting at the same time
            calls.append(key)
            return None if len(calls) == 1 else real(self, key)

        monkeypatch.setattr(ProposalRepository, "active_on", late)
        again = propose(database, title="t2")
        assert again == first
        assert get(database, again).title == "t2"

    def test_a_proposal_that_cannot_be_recorded(self, database, monkeypatch):
        monkeypatch.setattr(ProposalRepository, "active_on", lambda self, key: None)
        monkeypatch.setattr(ProposalRepository, "add_unique", lambda self, proposal: False)
        with pytest.raises(InvalidOperationError, match="try again"):
            propose(database)

    def test_two_answers_at_once_start_one_session(self, database, repo, monkeypatch):
        pid, _tid, _workdir = proposed_by_run(database, repo)
        real = ProposalRepository._get_by_id

        def claimed_meanwhile(self, entity_id):
            row = real(self, entity_id)
            # Another tab claims it first: the row this session holds still says "open".
            self.session.execute(
                update(Proposal)
                .where(proposal_table.c.id == entity_id)
                .values(status="answered")
                .execution_options(synchronize_session=False)
            )
            assert row.status == "open"
            return row

        monkeypatch.setattr(ProposalRepository, "_get_by_id", claimed_meanwhile)
        with pytest.raises(InvalidOperationError, match="not waiting for an answer"):
            answer(database, pid, option=0)
        monkeypatch.undo()
        with database.session() as db:
            assert db.query(Task).filter_by(proposal_id=pid).count() == 0  # refused: no session queued

    def test_settling_a_decision_of_a_run_without_worktree(self, database, repo):
        tid = run_row(database, repo)
        item_row(database, fingerprint="x", state="done", payload={"ref": "g/app!11"})
        pid = propose(database, url=URL.replace("/7#", "/11#"), run_id=tid)
        assert settle(database) == 1
        assert get(database, pid).status == "resolved"


class TestApproveOption:
    """An option that approves a merge request: Charles approves it itself, with no session."""

    OPTIONS = ({"label": "Approve", "action": APPROVE}, "Not now")

    @pytest.fixture
    def approvals(self, monkeypatch):
        calls = []
        monkeypatch.setattr(gitlab_actions, "approve", lambda host, ref, *, sha: calls.append((host, ref, sha)))
        return calls

    def test_picked_alone_it_approves_and_closes_with_no_session(self, database, repo, approvals):
        gitlab_on(database)
        pid, tid, _workdir = proposed_by_run(database, repo)
        propose(database, title="Approve?", options=self.OPTIONS, run_id=tid)
        answer(database, pid, option=0)
        assert approvals == [("gitlab.example", "g/app!7", SHA)]
        row = get(database, pid)
        assert row.status == "resolved"
        assert [(m["role"], m["text"]) for m in row.messages] == [
            ("user", "Option 1: Approve"),
            ("charles", "Approved g/app!7 at 01234567."),
        ]
        with database.session() as db:
            assert db.query(Task).filter_by(proposal_id=pid).count() == 0

    def test_gitlab_refusing_closes_it_with_the_reason(self, database, repo, monkeypatch):
        gitlab_on(database)
        pid = propose(database, options=self.OPTIONS)

        def refused(host, ref, *, sha):
            raise ProviderError("glab: 409 Conflict")

        monkeypatch.setattr(gitlab_actions, "approve", refused)
        answer(database, pid, option=0)
        row = get(database, pid)
        assert (row.status, row.messages[-1]["text"]) == ("resolved", "Not approved: glab: 409 Conflict")

    def test_an_unexpected_error_still_closes_it(self, database, repo, monkeypatch):
        gitlab_on(database)
        pid = propose(database, options=self.OPTIONS)
        monkeypatch.setattr(gitlab_actions, "approve", lambda host, ref, *, sha: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            answer(database, pid, option=0)
        row = get(database, pid)
        assert row.status == "resolved"
        assert row.messages[-1]["text"].startswith("Not approved: g/app!7 at 01234567, unexpected error")

    def test_without_gitlab_turned_on_nothing_happens(self, database, repo, approvals):
        pid = propose(database, options=self.OPTIONS)
        with pytest.raises(InvalidOperationError, match="Turn on GitLab"):
            answer(database, pid, option=0)
        assert (approvals, get(database, pid).status) == ([], "open")

    def test_another_answer_claimed_it_first(self, database, repo, approvals, monkeypatch):
        gitlab_on(database)
        pid = propose(database, options=self.OPTIONS)
        monkeypatch.setattr(ProposalRepository, "claim", lambda self, row: False)
        with pytest.raises(InvalidOperationError, match="not waiting for an answer"):
            answer(database, pid, option=0)
        assert approvals == []

    def test_words_or_another_option_go_to_a_session(self, database, repo, approvals):
        gitlab_on(database)
        pid, tid, _workdir = proposed_by_run(database, repo)
        propose(database, title="Approve?", options=self.OPTIONS, run_id=tid)
        assert answer(database, pid, option=0, text="approve, then merge it") != tid
        assert approvals == []
        assert get(database, pid).status == "answered"

    def test_a_wrong_action_is_refused(self, database):
        with pytest.raises(DomainValidationError, match="only action"):
            propose(database, options=[{"label": "Merge", "action": {"kind": "merge"}}, "No"])
        bad_sha = APPROVE | {"sha": "abc1234"}
        with pytest.raises(DomainValidationError, match="full head sha"):
            propose(database, options=[{"label": "Approve", "action": bad_sha}, "No"])
        with pytest.raises(DomainValidationError, match="full head sha"):
            propose(database, options=[{"label": "Approve", "action": APPROVE | {"ref": "g/app#7"}}, "No"])
