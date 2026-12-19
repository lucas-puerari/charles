"""Task aggregate: queueing checks, the run's states, and what running runs hold."""

from datetime import UTC
from datetime import datetime

import pytest

from charles.core.exceptions import DomainValidationError
from charles.integrations.agent_cli.rules import AGENT_CLI_RULES
from charles.modules.tasks.domain.events import RunFinished
from charles.modules.tasks.domain.events import RunStarted
from charles.modules.tasks.domain.model import RESULT_MAX
from charles.modules.tasks.domain.model import Busy
from charles.modules.tasks.domain.model import RunContext
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.domain.model import inside
from charles.modules.tasks.domain.model import usage_limit

T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)
T1 = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)


def context(folders=("/work",), docs=None) -> RunContext:
    return RunContext(workspace_folders=tuple(folders), docs_page=docs)


def queue(ctx=None, **over) -> Task:
    fields = {
        "title": "Fix CI",
        "prompt": "do it",
        "project_dir": "/work/app",
        "cli": "claude",
        "model": None,
        "effort": None,
        "allowed_tools": None,
        "agent_id": None,
        "schedule_id": None,
        "source_item_id": None,
        "prompt_id": None,
        "prompt_version": None,
    } | over
    return Task.queue(**fields, at=T0, context=ctx or context(), rules=AGENT_CLI_RULES)


class TestQueue:
    def test_a_queued_run(self):
        task = queue(title="x" * 400, allowed_tools=("Read",), agent_id=4, prompt_id=2, prompt_version=3)
        assert (task.status, task.mode, task.cli, task.allowed_tools) == ("queued", "auto", "claude", ["Read"])
        assert len(task.title) == 300
        assert (task.agent_id, task.prompt_id, task.prompt_version) == (4, 2, 3)
        assert task.created_at == task.updated_at == T0
        assert task.prompt == "do it"
        assert task.events == []

    def test_points_the_agent_at_the_documentation(self):
        task = queue(ctx=context(docs=("Docs", "https://n/root", "Notion, readable with the ntn CLI")))
        assert task.prompt == "do it\n\nProject documentation (Notion, readable with the ntn CLI): Docs https://n/root"

    @pytest.mark.parametrize(
        ("over", "ctx", "message"),
        [
            ({"cli": "nope"}, context(folders=()), "Charles can start"),  # the CLI is checked first
            ({}, context(folders=()), "Set up the workspace"),
            ({"project_dir": "/elsewhere"}, context(), "outside the workspace"),
        ],
    )
    def test_refused(self, over, ctx, message):
        with pytest.raises(DomainValidationError, match=message):
            queue(ctx=ctx, **over)


def test_inside():
    assert inside("/work/app/x", ["/work/app"])
    assert inside("/work/app", ["/work/app"])
    assert not inside("/work/other", ["/work/app"])


class TestStates:
    def stored(self, **kw) -> Task:
        task = Task(title="t", prompt="p", project_dir="/w", created_at=T0, updated_at=T0, **kw)
        task.id = 7
        return task

    def test_defaults_of_a_stored_run(self):
        task = Task(title="t", prompt="p", project_dir="/w", created_at=T0, updated_at=T0)
        assert (task.mode, task.status, task.allowed_tools, task.id) == ("manual", "queued", [], None)

    def test_start_asks_for_its_session_and_links_it_later(self):
        task = self.stored(cli="claude")
        task.start(pid=42, workdir="/w/.charles/worktrees/run-7", session_external_id="sid", at=T1)
        assert (task.status, task.pid, task.worktree_path, task.session_id) == (
            "running",
            42,
            "/w/.charles/worktrees/run-7",
            None,
        )
        assert task.claimed_at == task.updated_at == T1
        assert task.events == [
            RunStarted(
                run_id=7, cli="claude", session_external_id="sid", workdir="/w/.charles/worktrees/run-7", title="t"
            )
        ]
        task.link_session(9)
        assert task.session_id == 9

    def test_fail_to_start_keeps_the_head_of_the_reason(self):
        task = self.stored(pid=5)
        task.fail_to_start("x" * (RESULT_MAX + 10), T1)
        assert (task.status, len(task.result), task.pid) == ("failed", RESULT_MAX, 5)
        assert task.finished_at == task.updated_at == T1
        assert task.events == [RunFinished(run_id=7, ok=False, output="x" * (RESULT_MAX + 10))]

    def test_an_orphan_has_no_process(self):
        task = self.stored(status="running", pid=5)
        task.orphan("restarted", T1)
        assert (task.status, task.result, task.pid) == ("failed", "restarted", None)

    def test_finish_keeps_the_tail_of_the_output(self):
        task = self.stored(status="running", pid=5)
        task.finish(exit_code=0, output="a" + "b" * RESULT_MAX, at=T1)
        assert (task.status, task.exit_code, task.pid, task.result) == ("done", 0, None, "b" * RESULT_MAX)
        assert task.finished_at == task.updated_at == T1
        failed = self.stored(status="running")
        failed.finish(exit_code=3, output="", at=T1)
        assert (failed.status, failed.exit_code, failed.result) == ("failed", 3, None)
        assert task.events + failed.events == [
            RunFinished(run_id=7, ok=True, output="a" + "b" * RESULT_MAX),
            RunFinished(run_id=7, ok=False, output=""),
        ]

    def test_an_answer_ending_on_an_api_error_fails(self):
        slept = "I'll wait for it. API Error: Your computer went to sleep mid-response."
        task = self.stored(status="running")
        task.finish(exit_code=0, output=f"Checking the MRs.\n{slept}\n", at=T1)
        assert (task.status, task.exit_code, task.result) == ("failed", 0, f"Checking the MRs.\n{slept}\n")
        assert task.events == [RunFinished(run_id=7, ok=False, output=f"Checking the MRs.\n{slept}\n")]
        quoted = self.stored(status="running")
        quoted.finish(exit_code=0, output="The job logged API Error: 503.\nFixed the retry.", at=T1)
        assert quoted.status == "done"

    def test_an_answer_that_is_a_usage_limit_message_fails(self):
        task = self.stored(status="running")
        task.finish(exit_code=0, output="You've hit your limit · resets 3pm (Europe/Rome)", at=T1)
        assert task.status == "failed"
        assert task.events[0].usage_limit == "You've hit your limit · resets 3pm (Europe/Rome)"
        # The agent's work, even when it talks about limits: long, a limit line not last, or not in a CLI's words.
        for output in (
            "You've hit your limit, said the log.\n" + "x" * 600,
            "The CLI said: You've hit your limit.\nI waited and retried: done.",
            "Raised the usage limit from 5 to 10.",
        ):
            work = self.stored(status="running")
            work.finish(exit_code=0, output=output, at=T1)
            assert (work.status, work.events[0].usage_limit) == ("done", None)


CODEX_LIMIT = "Error: Codex error: The usage limit has been reached"


@pytest.mark.parametrize(
    ("text", "line"),
    [
        # pi on Codex, framed by its TUI: the line without the frames and extra spaces.
        (f"working\n───  {CODEX_LIMIT}  ───\n If this looks like a pi bug, use /bug\n~/Projects", CODEX_LIMIT),
        ("⎿  5-hour limit reached ∙ resets 2am", "⎿ 5-hour limit reached ∙ resets 2am"),
        (
            "You exceeded your current quota, please check your plan",
            "You exceeded your current quota, please check your plan",
        ),
        ("Error: Retry failed after 3 attempts: fetch failed", None),
        ("Context limit reached · /compact or /clear to continue", None),
        (None, None),
    ],
)
def test_usage_limit_finds_the_cli_line(text, line):
    assert usage_limit(text) == line


class TestBusy:
    def run(self, **kw) -> Task:
        return Task(title="t", prompt="p", project_dir="/w", created_at=T0, updated_at=T0, **kw)

    def test_what_running_runs_hold(self):
        running = [self.run(agent_id=1), self.run(agent_id=2, resume_external_id="s2"), self.run()]
        busy = Busy.of(running, {"s9"})
        assert (busy.sessions, busy.agents, busy.resuming) == ({"s9"}, {1, 2}, {2})
        assert busy.holds(self.run(resume_external_id="s9"))  # its session is at work
        assert busy.holds(self.run(resume_external_id="s1", agent_id=1))  # its agent is at work
        assert not busy.holds(self.run(resume_external_id="s1", agent_id=3))
        assert busy.holds(self.run(agent_id=2))  # a resumed run of its agent is at work
        assert not busy.holds(self.run(agent_id=1))

    def test_a_started_run_holds_its_session_and_agent(self):
        busy = Busy(sessions=set(), agents=set(), resuming=set())
        busy.add(self.run(status="failed", agent_id=1, resume_external_id="s"))  # did not start: holds nothing
        assert (busy.sessions, busy.agents, busy.resuming) == (set(), set(), set())
        busy.add(self.run(status="running", agent_id=1, resume_external_id="s"))
        busy.add(self.run(status="running", agent_id=2))
        busy.add(self.run(status="running"))
        assert (busy.sessions, busy.agents, busy.resuming) == ({"s"}, {1, 2}, {1})
