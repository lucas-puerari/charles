"""tmux calls: always ``tmux -L charles`` with an argv (never a shell), text typed literally."""

import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from charles.integrations.tmux import client as tmux

PANES = tmux.panes
AVAILABLE = tmux.available
START = tmux.start


class Tmux:
    """Records tmux calls and answers each with ``(returncode, stdout, stderr)`` from ``replies`` by subcommand."""

    def __init__(self, replies=None) -> None:
        self.calls: list[tuple[list[str], str | None]] = []
        self.replies = replies or {}

    def __call__(self, argv, *, input=None, **_kw):  # ruff: ignore[builtin-parameter-shadowing] - subprocess.run's keyword
        self.calls.append((argv, input))
        code, out, err = self.replies.get(argv[3], (0, "", ""))
        if isinstance(code, BaseException):
            raise code
        return subprocess.CompletedProcess(argv, code, out, err)

    def args(self) -> list[list[str]]:
        return [argv[3:] for argv, _ in self.calls]


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(tmux, "panes", PANES)  # undo the suite's "no terminals"
    monkeypatch.setattr(tmux, "available", AVAILABLE)
    monkeypatch.setattr(tmux, "start", START)  # undo the suite's "no real tmux": subprocess is faked below
    calls = Tmux()
    monkeypatch.setattr(tmux.subprocess, "run", calls)
    return calls


def test_available_when_on_the_path_in_a_supported_version(fake, monkeypatch):
    monkeypatch.setattr(tmux.shutil, "which", lambda name: f"/opt/bin/{name}")
    fake.replies["-V"] = (0, "tmux 3.5a\n", "")
    assert tmux.available()
    fake.replies["-V"] = (0, "tmux 3.1c\n", "")
    assert not tmux.available()  # too old
    fake.replies["-V"] = (0, "tmux next\n", "")
    assert not tmux.available()  # cannot tell
    monkeypatch.setattr(tmux.shutil, "which", lambda _name: None)
    assert not tmux.available()


def test_start_runs_the_cli_itself_detached_in_its_folder(fake):
    fake.replies["new-session"] = (0, "4242\n", "")
    pid = tmux.start(
        "charles-run-7", ["claude", "--", "- a prompt; rm -rf /"], cwd="/w", env={"A": "1"}, keep_dead=True
    )
    assert pid == 4242
    argv, _ = fake.calls[0]
    assert argv[:3] == ["tmux", "-L", "charles"]
    assert argv[3:] == [
        "new-session", "-d", "-P", "-F", "#{pane_pid}", "-s", "charles-run-7", "-c", "/w",
        "-x", "200", "-y", "50", "-eA=1", "--", "claude", "--", "- a prompt; rm -rf /",
        ";", "set-option", "-w", "-t", "charles-run-7", "remain-on-exit", "on",
    ]  # fmt: skip


def test_start_without_keep_dead_and_its_failures(fake):
    fake.replies["new-session"] = (0, "1\n", "")
    assert tmux.start("s", ["pi"], cwd="/w") == 1
    assert ";" not in fake.calls[0][0]
    fake.replies["new-session"] = (0, "", "")
    with pytest.raises(tmux.TerminalError, match="did not say"):
        tmux.start("s", ["pi"], cwd="/w")
    fake.replies["new-session"] = (1, "", "duplicate session: s")
    with pytest.raises(tmux.TerminalError, match="duplicate session"):
        tmux.start("s", ["pi"], cwd="/w")
    fake.replies["new-session"] = (1, "", "")
    with pytest.raises(tmux.TerminalError, match="exited with 1"):
        tmux.start("s", ["pi"], cwd="/w")


def test_a_long_argv_goes_through_a_private_file_the_pane_reads_then_removes(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(tmux.tempfile, "tempdir", str(tmp_path))
    fake.replies["new-session"] = (0, "4242\n", "")
    prompt = "review " * 4000  # about 28 KiB: more than tmux takes in one command
    argv = ["claude", "--", prompt]
    assert tmux.start("charles-run-7", argv, cwd="/w") == 4242
    command = fake.args()[0][fake.args()[0].index("--") + 1 :]
    assert command[:4] == [tmux.sys.executable, "-I", "-c", tmux._EXEC_FROM_FILE]
    path = Path(command[4])
    assert path.parent == tmp_path
    assert path.stat().st_mode & 0o777 == 0o600  # only this user can read the prompt
    assert json.loads(path.read_text(encoding="utf-8")) == argv
    # What the pane runs: read the argv, remove the file, become the program with that argv.
    echo = [sys.executable, "-c", "import sys; print(len(sys.argv[1]))", prompt]
    path.write_text(json.dumps(echo), encoding="utf-8")
    # Popen: the fixture fakes ``subprocess.run`` for tmux, this runs for real.
    with subprocess.Popen([*command[:4], str(path)], stdout=subprocess.PIPE, text=True) as pane:
        out, _ = pane.communicate(timeout=30)
    assert out.strip() == str(len(prompt))
    assert not path.exists()


def test_a_short_argv_is_the_panes_own_command(fake):
    fake.replies["new-session"] = (0, "1\n", "")
    tmux.start("s", ["claude", "--", "Review"], cwd="/w")
    assert fake.args()[0][-3:] == ["claude", "--", "Review"]


def test_a_failed_start_removes_the_argv_file(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(tmux.tempfile, "tempdir", str(tmp_path))
    fake.replies["new-session"] = (1, "", "duplicate session: s")
    with pytest.raises(tmux.TerminalError, match="duplicate session"):
        tmux.start("s", ["claude", "x" * 10_000], cwd="/w")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("error", "message"),
    [(FileNotFoundError(), "not installed"), (subprocess.TimeoutExpired("tmux", 5), "tmux failed")],
)
def test_a_tmux_that_cannot_run_is_a_terminal_error(fake, error, message):
    fake.replies["new-session"] = (error, "", "")
    with pytest.raises(tmux.TerminalError, match=message):
        tmux.start("s", ["pi"], cwd="/w")


def test_panes_and_what_they_tell(fake):
    fake.replies["list-panes"] = (
        0,
        "charles-run-1\t11\t0\t\ncharles-run-2\t\t1\t3\nbroken line\ncharles-x\tnot-a-pid\t0\t\n",
        "",
    )
    assert tmux.panes() == [
        tmux.Pane(session="charles-run-1", pid=11, dead=False, exit_status=None),
        tmux.Pane(session="charles-run-2", pid=None, dead=True, exit_status=3),  # tmux forgets a dead pane's pid
    ]
    assert tmux.pane("charles-run-2").exit_status == 3
    assert tmux.pane("missing") is None
    assert tmux.live_targets() == {11: "charles-run-1"}


def test_no_server_means_no_panes(fake):
    fake.replies["list-panes"] = (1, "", "no server running on /tmp/tmux-501/charles")
    assert tmux.panes() == []


def test_someone_typing_reads_the_attached_clients(fake):
    fake.replies["list-clients"] = (0, "100\n130\n", "")
    assert tmux.last_typed("s") == 130
    assert tmux.someone_typing("s", now=135)
    assert not tmux.someone_typing("s", now=140)
    fake.replies["list-clients"] = (0, "", "")
    assert tmux.last_typed("s") is None
    assert not tmux.someone_typing("s")
    fake.replies["list-clients"] = (1, "", "can't find session: s")
    assert tmux.last_typed("s") is None


def test_someone_typing_now_by_default(fake, monkeypatch):
    fake.replies["list-clients"] = (0, "1000\n", "")
    monkeypatch.setattr(tmux, "time", SimpleNamespace(time=lambda: 1005.0))
    assert tmux.someone_typing("s")


def test_one_line_is_typed_literally_then_submitted(fake):
    tmux.send_text("s", "Enter; C-c")
    assert fake.args() == [["send-keys", "-t", "s", "-l", "--", "Enter; C-c"], ["send-keys", "-t", "s", "Enter"]]


def test_several_lines_are_one_bracketed_paste(fake):
    tmux.send_text("s", "first\nsecond", submit=False)
    assert fake.args() == [
        ["load-buffer", "-b", "s-input", "-"],
        ["paste-buffer", "-p", "-d", "-b", "s-input", "-t", "s"],
    ]
    assert fake.calls[0][1] == "first\nsecond"


def test_empty_text_only_submits(fake):
    tmux.send_text("s", "")
    assert fake.args() == [["send-keys", "-t", "s", "Enter"]]


def test_keys_and_close(fake):
    tmux.send_keys("s", [])
    tmux.send_keys("s", ["2"])
    assert tmux.close("s")
    fake.replies["kill-session"] = (1, "", "can't find session")
    assert not tmux.close("s")
    assert fake.args()[:2] == [["send-keys", "-t", "s", "2"], ["kill-session", "-t", "s"]]


def test_names():
    assert tmux.run_session_name(7) == "charles-run-7"
    assert tmux.run_id_of("charles-run-7") == 7
    assert [tmux.run_id_of(n) for n in ("charles-claude-1", "charles-run-x", None)] == [None, None, None]
    assert tmux.attach_argv("s") == ["tmux", "-L", "charles", "attach-session", "-t", "s"]


def test_version_and_status(fake, monkeypatch):
    monkeypatch.setattr(tmux.shutil, "which", lambda _name: "/opt/bin/tmux")
    fake.replies["-V"] = (0, "tmux 3.5a\n", "")
    fake.replies["list-panes"] = (0, "charles-run-1\t11\t0\t\ncharles-run-2\t12\t1\t0\n", "")
    assert tmux.version() == ("tmux 3.5a", (3, 5))
    assert tmux.status() == tmux.Status(path="/opt/bin/tmux", version="tmux 3.5a", supported=True, terminals=1)
    fake.replies["-V"] = (0, "tmux 3.1c\n", "")
    assert not tmux.status().supported
    fake.replies["-V"] = (0, "tmux next\n", "")
    assert tmux.version() is None
    fake.replies["-V"] = (1, "", "")
    assert tmux.version() is None
    monkeypatch.setattr(tmux.shutil, "which", lambda _name: None)
    assert tmux.status() == tmux.Status(path=None, version=None, supported=False, terminals=0)


def test_screen_drops_trailing_blank_lines(fake):
    fake.replies["capture-pane"] = (0, "hello\n  1. Red\n\n\n", "")
    assert tmux.screen("s") == "hello\n  1. Red"
    assert fake.args() == [["capture-pane", "-p", "-t", "s"]]
