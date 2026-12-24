"""The runner with runs that continue a proposal: real processes and worktrees, the CLI a fake script."""

from pathlib import Path
import subprocess
import sys
import threading

import pytest

from charles.app.bootstrap import bootstrap
from charles.core import clock
from charles.integrations.agent_cli import launcher
from charles.modules.agents.domain.model import Agent
from charles.modules.prompts.domain.model import Prompt
from charles.modules.proposals.domain.model import Proposal
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.tasks.domain.events import RunFinished
from charles.modules.tasks.domain.model import Task
from tests.conftest import allow_workspace
from tests.utils.proposals import OPTIONS
from tests.utils.proposals import URL
from tests.utils.proposals import answer
from tests.utils.proposals import propose
from tests.utils.proposals import proposed_by_run
from tests.utils.proposals import resolve
from tests.utils.proposals import run_row
from tests.utils.runs import git_repo
from tests.utils.runs import make_runner
from tests.utils.runs import reconcile_orphans
from tests.utils.runs import wait_done


@pytest.fixture
def repo(tmp_path, database):
    allow_workspace(database, tmp_path)
    return git_repo(tmp_path / "app")


class TestRunner:
    def test_resumed_run_puts_its_answer_in_the_chat_and_keeps_the_worktree(self, database, repo, monkeypatch):
        # The prompt (last argument) is left out: a long one would push the rest out of the kept output.
        script = "import os,sys; print(sys.argv[1:-1], os.getcwd(), os.environ['CHARLES_RUN_ID'])"
        monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", script, launcher.PROMPT])
        monkeypatch.setitem(
            launcher.RESUME_TEMPLATES,
            "fake",
            [sys.executable, "-c", script, "--resume", launcher.SESSION_ID, launcher.PROMPT],
        )
        pid, _tid, workdir = proposed_by_run(database, repo, cli_name="fake")
        run_id = answer(database, pid, text="go")
        assert make_runner(database).step() == 1
        done = wait_done(database, run_id)
        assert "'--resume', 'sess-1'" in done.result
        assert str(workdir) in done.result
        assert done.result.rstrip().endswith(str(run_id))  # the agent knows its run id
        assert workdir.is_dir()  # the proposal is open again: its session may be resumed once more
        with database.session() as db:
            row = db.get(Proposal, pid)
            assert row.status == "open"
            assert row.messages[-1]["role"] == "agent"
            assert row.messages[-1]["run_id"] == run_id
            session = db.get(AgentSession, done.session_id)
            assert session.external_id == "sess-1"

    def test_failed_run_and_resolved_proposal(self, database, repo, monkeypatch):
        monkeypatch.setitem(
            launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import sys; sys.exit(3)", launcher.PROMPT]
        )
        pid, _tid, _workdir = proposed_by_run(database, repo, cli_name="fake")
        run_id = answer(database, pid, text="go")
        with database.session() as db:
            db.get(Task, run_id).worktree_path = None  # no worktree to resume in: a fresh one
        assert make_runner(database).step() == 1
        done = wait_done(database, run_id)
        assert done.status == "failed"
        with database.session() as db:
            row = db.get(Proposal, pid)
            assert row.messages[-1]["text"].startswith("The session failed")
            assert row.status == "open"
        resolve(database, pid, summary=None, by="agent")
        bootstrap(database).handle(RunFinished(run_id=done.id, ok=True, proposal_id=pid, output="late"))
        with database.session() as db:
            assert db.get(Proposal, pid).status == "resolved"  # a resolved proposal stays resolved
        # The proposal is open again, but that CLI cannot resume a session: nothing to keep the worktree for.
        assert not Path(done.worktree_path).exists()

    def test_the_run_and_its_proposal_end_together(self, database, repo, monkeypatch):
        """When recording the run's end fails, the proposal is not handed back either: both roll back."""
        monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "print('done')", launcher.PROMPT])
        pid, _tid, _workdir = proposed_by_run(database, repo, cli_name="fake")
        run_id = answer(database, pid, text="go")
        with database.session() as db:
            db.get(Task, run_id).worktree_path = None

        def broken(self, **kw):
            raise RuntimeError("database gone")

        monkeypatch.setattr(Task, "finish", broken)
        runner = make_runner(database)
        waited, real_wait = threading.Event(), runner._wait

        def wait(*args):
            try:
                real_wait(*args)
            except RuntimeError:
                pass  # before the fix the waiter raised; either way the state below is what matters
            finally:
                waited.set()

        monkeypatch.setattr(runner, "_wait", wait)
        assert runner.step() == 1
        assert waited.wait(5)
        with database.session() as db:
            assert db.get(Task, run_id).status == "running"  # left for the next startup's orphan pass
            row = db.get(Proposal, pid)
            assert (row.status, row.messages[-1]["role"]) == ("answered", "user")  # no answer from the run


class TestRunnerSafety:
    def test_resumes_of_one_session_and_of_one_agent_never_overlap(self, database, repo, monkeypatch):
        monkeypatch.setitem(
            launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import time; time.sleep(0.4)", launcher.PROMPT]
        )
        monkeypatch.setitem(
            launcher.RESUME_TEMPLATES,
            "fake",
            [sys.executable, "-c", "import time; time.sleep(0.4)", launcher.PROMPT, launcher.SESSION_ID],
        )
        pid, tid, _workdir = proposed_by_run(database, repo, cli_name="fake")
        with database.session() as db:
            db.get(Task, tid).agent_id = None
        second = propose(database, url=URL.replace("note_1", "note_2"), options=OPTIONS, run_id=tid)
        first_run = answer(database, pid, text="a")
        second_run = answer(database, second, text="b")
        runner = make_runner(database)
        assert runner.step() == 1  # same session: one at a time
        assert runner.step() == 0
        wait_done(database, first_run)
        assert runner.step() == 1
        wait_done(database, second_run)

    def test_agent_runs_wait_for_a_resumed_run_of_the_agent(self, database, repo, monkeypatch):
        monkeypatch.setitem(
            launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "import time; time.sleep(0.4)", launcher.PROMPT]
        )
        monkeypatch.setitem(
            launcher.RESUME_TEMPLATES,
            "fake",
            [sys.executable, "-c", "import time; time.sleep(0.4)", launcher.PROMPT, launcher.SESSION_ID],
        )
        pid, tid, _workdir = proposed_by_run(database, repo, cli_name="fake")
        with database.session() as db:
            now = clock.now()
            prompt = Prompt("Mine", "Do it", created_at=now, updated_at=now)
            db.add(prompt)
            db.flush()
            agent = Agent(name="Fixer", cli="fake", prompt_id=prompt.id, created_at=now, updated_at=now)
            db.add(agent)
            db.flush()
            agent_id = agent.id
            db.get(Task, tid).agent_id = agent_id
        resume_run = answer(database, pid, text="a")
        with database.session() as db:
            assert db.get(Task, resume_run).agent_id == agent_id
        later = run_row(database, repo, cli="fake", status="queued", agent_id=agent_id)
        runner = make_runner(database)
        assert runner.step() == 1  # the resume starts; the agent's next run waits for it
        assert runner.step() == 0
        wait_done(database, resume_run)
        assert runner.step() == 1
        wait_done(database, later)

    def test_an_orphan_whose_process_still_runs_keeps_its_proposal(self, database, repo):
        """Handing the proposal back would let an answer resume the CLI session next to the live process."""
        pid, _tid, workdir = proposed_by_run(database, repo, cli_name="fake")
        run_id = answer(database, pid, text="go")
        alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            with database.session() as db:
                task = db.get(Task, run_id)
                task.status, task.pid, task.cli = "running", alive.pid, None  # Charles cannot tell whose it is
            assert reconcile_orphans(database) == 1
            with database.session() as db:
                row = db.get(Proposal, pid)
                assert (row.status, row.messages[-1]["role"]) == ("answered", "user")
                task = db.get(Task, run_id)
                assert task.status == "failed"
                assert f"pid {alive.pid}" in task.result
                assert "mark the proposal resolved in Needs you" in task.result
            assert workdir.is_dir()
        finally:
            alive.kill()
            alive.wait()

    def test_a_run_that_cannot_start_gives_the_proposal_back(self, database, repo, monkeypatch):
        pid, _tid, _workdir = proposed_by_run(database, repo, cli_name="fake")
        run_id = answer(database, pid, text="a")
        with database.session() as db:
            db.get(Task, run_id).cli = "nothing"  # a CLI Charles cannot start (never a real one in tests)
        assert make_runner(database).step() == 1
        with database.session() as db:
            assert db.get(Task, run_id).status == "failed"
            row = db.get(Proposal, pid)
            assert row.status == "open"
            assert "cannot start" in row.messages[-1]["text"]
            row.status = "answered"
            db.get(Task, run_id).status = "running"
        assert reconcile_orphans(database) == 1
        with database.session() as db:
            assert db.get(Proposal, pid).status == "open"
