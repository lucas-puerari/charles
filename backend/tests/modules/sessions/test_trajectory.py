"""Trajectories: steps from a conversation, failure signatures, and patterns across runs."""

import json
import os
from pathlib import Path

import pytest

from charles.modules.sessions import trajectory
from charles.modules.sessions.service.ingest.conversation import Entry
from charles.modules.sessions.service.ingest.conversation import UnavailableError
from charles.modules.sessions.service.ingest.conversation import make_entry
from charles.modules.sessions.trajectory import Step
from charles.modules.sessions.trajectory import TracedRun
from charles.modules.sessions.trajectory import signature
from charles.modules.sessions.trajectory import steps
from charles.modules.sessions.trajectory import summarize


def call(tool: str | None, args: object) -> Entry:
    text = args if isinstance(args, str) else json.dumps(args)
    return make_entry("tool_call", None, text, tool)


def result(tool: str | None, text: str = "ok", *, error: bool = False) -> Entry:
    return make_entry("tool_result", None, text, tool, is_error=error)


def bash(command: object) -> Entry:
    return call("Bash", {"command": command})


def categories(*entries: Entry) -> list[str]:
    return [s.category for s in steps(entries)]


class TestSteps:
    def test_shell_commands_by_what_they_do(self):
        assert categories(
            bash("cd /repo && FOO=1 uv run pytest -q"),
            bash("make check"),
            bash("git push origin main"),
            bash("git status"),
            bash("git"),
            bash("glab api projects"),
            bash("/usr/bin/grep -rn x ."),
            bash("python3 script.py"),
            bash(["ls", "-la"]),
            bash(""),
            bash("for f in *; do echo $f; done"),
            bash("for d in a b; do (cd $d && ruff check); done"),
            bash("g(){ git log; }; g"),
        ) == [
            "test",
            "test",
            "git",
            "read",
            "read",
            "provider",
            "read",
            "shell",
            "read",
            "shell",
            "shell",
            "test",
            "shell",
        ]

    def test_commands_of_every_cli(self):
        assert categories(
            call("exec_command", {"cmd": "rg foo"}),
            call("shell", {"command": ["git", "commit", "-m", "x"]}),
            call("exec", 'const r = await tools.exec_command({cmd:"glab mr list"}); text(r.output);'),
            call("exec", "not a command"),
            call("bash", {"other": 1}),
        ) == ["read", "git", "provider", "shell", "shell"]

    def test_tools_by_kind_and_bookkeeping_skipped(self):
        assert categories(
            call("Read", {}),
            call("Edit", {}),
            call("apply_patch", "*** Begin Patch"),
            call("Task", {}),
            call("TodoWrite", {}),
            call("mcp__x__y", {}),
            call(None, {}),
        ) == ["read", "edit", "edit", "agent", "other", "other"]

    def test_typed_prompts_only(self):
        entries = [
            make_entry("user", None, "fix it"),
            make_entry("user", None, "<system-reminder>x</system-reminder>"),
            make_entry("assistant", None, "done"),
        ]
        assert categories(*entries) == ["prompt"]

    def test_failures_matched_to_their_calls(self):
        out = steps(
            [
                bash("ls missing"),
                call("Read", {}),
                bash("glab api x"),
                result("Bash", "Exit code 1\nls: missing: No such file or directory", error=True),
                result("Read", "File does not exist.", error=True),
                result("Bash", 'Exit code 1\n{"id": 1}', error=True),
                result("Edit", "no call waits for this"),
                result(None, "nor this"),
            ]
        )
        assert out == (
            Step("read"),  # a reader that found nothing did not fail
            Step("read", failed=True, signature="read: File does not exist."),
            Step("provider", failed=True, signature="glab api: exit 1"),
        )

    def test_success_is_not_a_failure(self):
        assert steps([bash("make check"), result("Bash", "all good")]) == (Step("test"),)


class TestSignature:
    def test_traceback_names_its_exception(self):
        out = "Exit code 1\nTraceback (most recent call last):\n  File x\nKeyError: 'id'"
        assert signature("python3", out) == "python3: KeyError: 'id'"

    def test_error_line_normalized(self):
        out = "Exit code 2\n<tool_use_error>fatal: cannot open /tmp/a-1 at https://x.io/a?b 4a6e86464b5 in 120 ms"
        assert signature("git push", out) == "git push: fatal: cannot open <path> at <url> <id> in N ms"

    def test_first_line_of_a_tool_message(self):
        assert signature("monitor", "\n  Something odd\nmore") == "monitor: Something odd"

    def test_no_output(self):
        assert signature("x", "") == "x: no output"

    def test_capped(self):
        text = signature("x", "error " + "word " * 60)
        assert len(text) <= trajectory.SIGNATURE_MAX
        assert text.endswith("…")


class TestLoad:
    def write(self, path: Path, *records: dict) -> Path:
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        return path

    def test_remembers_an_unchanged_transcript(self, tmp_path, monkeypatch):
        trajectory.memo_clear()
        prompt = {"type": "user", "message": {"role": "user", "content": "go"}}
        path = self.write(tmp_path / "a.jsonl", prompt)
        assert trajectory.load("claude", str(path), "a", tmp_path / "oc.db") == (Step("prompt"),)
        reads = []
        monkeypatch.setattr(trajectory.conversation, "read_uncached", lambda *a: reads.append(a) or [])
        assert trajectory.load("claude", str(path), "a", tmp_path / "oc.db") == (Step("prompt"),)
        assert reads == []
        self.write(path, prompt, prompt)
        os.utime(path, ns=(1, 1))
        assert trajectory.load("claude", str(path), "a", tmp_path / "oc.db") == ()
        assert len(reads) == 1

    def test_forgets_the_oldest(self, tmp_path, monkeypatch):
        trajectory.memo_clear()
        monkeypatch.setattr(trajectory, "MEMO_SIZE", 1)
        first, second = self.write(tmp_path / "a.jsonl"), self.write(tmp_path / "b.jsonl")
        trajectory.load("claude", str(first), "a", tmp_path)
        trajectory.load("claude", str(second), "b", tmp_path)
        assert list(trajectory._memo) == [("claude", str(second))]

    def test_missing_transcript(self, tmp_path):
        with pytest.raises(UnavailableError, match="transcript not found"):
            trajectory.load("claude", str(tmp_path / "gone.jsonl"), "a", tmp_path)

    def test_read_each_time_without_a_transcript(self, tmp_path):
        with pytest.raises(UnavailableError, match="opencode database not found"):
            trajectory.load("opencode", None, "s1", tmp_path / "oc.db")
        with pytest.raises(UnavailableError, match="no transcript recorded"):
            trajectory.load("claude", None, "a", tmp_path)


class FakeArchive:
    """An archived source as ``archive.Source`` serves it: a stamp, and its bytes on each read."""

    def __init__(self, data: bytes | None, stamp: tuple[int, int] | None = (1, 1)):
        self.session_id, self.data, self.stamped, self.reads = 7, data, stamp, 0

    def stamp(self):
        return self.stamped

    def read(self):
        self.reads += 1
        return self.data


PROMPT = json.dumps({"type": "user", "message": {"role": "user", "content": "go"}}).encode() + b"\n"


class TestLoadArchived:
    def test_a_gone_transcript_is_read_from_its_archive_and_remembered(self, tmp_path):
        trajectory.memo_clear()
        archived = FakeArchive(PROMPT)
        gone = str(tmp_path / "gone.jsonl")
        assert trajectory.load("claude", gone, "a", tmp_path, archived) == (Step("prompt"),)
        assert trajectory.load("claude", gone, "a", tmp_path, archived) == (Step("prompt"),)
        assert archived.reads == 1
        archived.stamped, archived.data = (2, 2), PROMPT * 2
        assert trajectory.load("claude", gone, "a", tmp_path, archived) == (Step("prompt"), Step("prompt"))

    def test_nothing_archived(self, tmp_path):
        trajectory.memo_clear()
        gone = str(tmp_path / "gone.jsonl")
        with pytest.raises(UnavailableError, match="transcript not found"):
            trajectory.load("claude", gone, "a", tmp_path, FakeArchive(None, stamp=None))
        with pytest.raises(UnavailableError, match="transcript not found"):  # cleared since its stamp was read
            trajectory.load("claude", gone, "a", tmp_path, FakeArchive(None))

    def test_an_opencode_session_gone_from_opencode(self, tmp_path):
        part = json.dumps({"role": "user", "part": json.dumps({"type": "text", "text": "go"}), "time": 1})
        archived = FakeArchive(part.encode() + b"\n")
        assert trajectory.load("opencode", None, "s1", tmp_path / "oc.db", archived) == (Step("prompt"),)


def run(run_id: int, agent: str | None, *path: Step, status: str = "done") -> TracedRun:
    return TracedRun(
        id=run_id,
        title=f"Run {run_id}",
        agent=agent,
        status=status,
        finished_at=None,
        seconds=None,
        session_id=run_id,
        steps=path,
    )


FAIL = Step("shell", failed=True, signature="jq: exit 1")
OTHER = Step("provider", failed=True, signature="glab api: exit 1")


class TestSummarize:
    def test_patterns_by_agent(self):
        report = summarize(
            [
                run(3, "Reviewer", Step("prompt"), FAIL, FAIL),
                run(1, "Reviewer", Step("read"), FAIL, Step("prompt")),
                run(2, None, *[Step("edit"), Step("edit"), Step("test")] * 3, Step("test"), OTHER),
            ],
            unreadable=2,
        )
        assert (report.runs, report.unreadable) == (3, 2)
        reviewer, no_agent = report.by_agent
        assert reviewer == trajectory.AgentPatterns(
            agent="Reviewer",
            runs=2,
            median_steps=3.0,
            steps=6,
            failed_steps=3,
            repeated_failures=1,
            handed_back=1,
            fix_loops=0,
        )
        assert (no_agent.agent, no_agent.fix_loops, no_agent.failed_steps) == ("No agent", 1, 1)

    def test_widest_failures_first(self):
        report = summarize([run(1, "A", FAIL, FAIL, FAIL), run(2, "B", OTHER), run(3, None, OTHER)])
        assert [(s.signature, s.count, s.runs, s.agents, s.last_run_id) for s in report.signatures] == [
            ("glab api: exit 1", 2, 2, ["B", "No agent"], 3),
            ("jq: exit 1", 3, 1, ["A"], 1),
        ]

    def test_latest_runs_capped(self, monkeypatch):
        monkeypatch.setattr(trajectory, "RECENT_RUNS", 2)
        monkeypatch.setattr(trajectory, "MAX_STEPS", 1)
        report = summarize([run(1, "A", Step("read")), run(2, "A", Step("read"), FAIL), run(3, "A", status="failed")])
        assert [(r.id, r.total, len(r.steps), r.status) for r in report.recent] == [
            (3, 0, 0, "failed"),
            (2, 2, 1, "done"),
        ]

    def test_nothing(self):
        report = summarize([])
        assert (report.runs, report.by_agent, report.signatures, report.recent) == (0, [], [], [])
