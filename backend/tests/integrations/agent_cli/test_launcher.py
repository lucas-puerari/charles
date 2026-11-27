import os
import subprocess
import sys

import pytest

from charles.integrations.agent_cli import launcher


def test_build_argv_keeps_prompt_as_one_argument():
    argv = launcher.build_argv(
        ["x", launcher.PROMPT, "--id", launcher.SESSION_ID, f"run-{launcher.RUN_ID}"], "a b; rm -rf /", "sid", 7
    )
    assert argv == ["x", "a b; rm -rf /", "--id", "sid", "run-7"]


def test_run_env_per_cli():
    # claude would move a long Bash call to the background and go idle: Charles would close it mid-call
    assert launcher.run_env("claude", 7) == {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", launcher.RUN_ENV: "7"}
    assert launcher.run_env("pi", 7) == launcher.run_env("opencode", 7) == {launcher.RUN_ENV: "7"}


def test_model_args_per_cli():
    assert launcher.model_args("claude", "opus") == ["--model", "opus"]
    assert launcher.model_args("opencode", "anthropic/claude-x") == ["-m", "anthropic/claude-x"]
    assert launcher.model_args("pi", "openai/gpt-x") == ["--model", "openai/gpt-x"]
    for cli in ("claude", "opencode", "pi"):
        assert launcher.model_args(cli, None) == []
    assert launcher.model_args("fake", "opus") == []
    assert launcher.model_args(None, "opus") == []


def test_build_argv_with_and_without_model():
    for cli, template in launcher.RUN_TEMPLATES.items():
        plain = launcher.build_argv(template, "do it", "sid", 7)
        assert launcher.build_argv(template, "do it", "sid", 7, launcher.model_args(cli, None)) == plain
        with_model = launcher.build_argv(template, "do it", "sid", 7, launcher.model_args(cli, "m a"))
        flags = [launcher.MODEL_FLAG[cli], "m a"]
        # Before ``--`` when the template has one (the prompt stays last), else after the prompt flag.
        assert with_model == ([*plain[:-2], *flags, *plain[-2:]] if "--" in plain else [*plain, *flags])


def test_allowed_tools_args():
    # Charles' own CLI always comes on top, so any run can leave a decision to the user.
    assert launcher.allowed_tools_args("claude", ["Bash(git:*)", "Read"]) == [
        "--allowedTools",
        "Bash(git:*),Read,Bash(charles propose:*),Bash(charles proposal:*)",
    ]
    assert launcher.allowed_tools_args("pi", ["Bash(git:*)"]) == []  # no permission prompts to skip
    assert launcher.allowed_tools_args("claude", []) == [
        "--allowedTools",
        "Bash(charles propose:*),Bash(charles proposal:*)",
    ]
    assert launcher.allowed_tools_args("claude", ["Bash(charles propose:*)"]) == [
        "--allowedTools",
        "Bash(charles propose:*),Bash(charles proposal:*)",
    ]  # once


def test_effort_args_per_cli():
    assert launcher.effort_args("claude", "max") == ["--effort", "max"]
    assert launcher.effort_args("opencode", "high") == ["--variant", "high"]
    assert launcher.effort_args("pi", "off") == ["--thinking", "off"]
    assert launcher.effort_args("codex", "xhigh") == ["-c", 'model_reasoning_effort="xhigh"']
    assert launcher.effort_args("pi", None) == []
    assert launcher.effort_args(None, "high") == []


def _raise(exc):
    def fake(*args, **kwargs):
        raise exc

    return fake


def test_still_running_tells_a_live_cli_from_a_reused_pid(monkeypatch):
    monkeypatch.setitem(launcher.RUN_TEMPLATES, "fake", [sys.executable, "-c", "x", launcher.PROMPT])
    cli = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    other = subprocess.Popen(["sleep", "30"])
    dead = subprocess.Popen(["true"])
    dead.wait()
    try:
        assert launcher.still_running(cli.pid, "fake")
        assert not launcher.still_running(other.pid, "fake")  # alive, but another program got the pid
        assert not launcher.still_running(dead.pid, "fake")
        assert launcher.still_running(other.pid, "unknown")  # cannot tell: left alone
        monkeypatch.setattr(os, "kill", _raise(PermissionError()))
        monkeypatch.setattr(subprocess, "run", _raise(OSError("no ps")))
        assert launcher.still_running(other.pid, "fake")  # someone else's process, and no ps to tell
    finally:
        monkeypatch.undo()
        for process in (cli, other):
            process.kill()
            process.wait()


@pytest.mark.parametrize(
    "prompt",
    ["- Always run make check", "---\ntitle: example", "--dangerously-skip-permissions", "<session_id> <run_id>"],
)
def test_runs_and_resumes_keep_the_prompt_one_argument_after_the_options(prompt: str):
    expected = {
        "claude": ["claude", "--permission-mode", "auto", "--session-id", "sid", "--", prompt],
        "opencode": ["opencode", f"--prompt={prompt}"],
        "pi": ["pi", "--session-id", "sid", "--", prompt],
        "codex": ["codex", "--approve-for-me", "--", prompt],
    }
    for cli, template in launcher.RUN_TEMPLATES.items():
        assert launcher.build_argv(template, prompt, "sid", 7) == expected[cli]
    assert launcher.build_argv(launcher.RESUME_TEMPLATES["claude"], prompt, "sid", 7, ["--model", "m"]) == [
        "claude", "--permission-mode", "auto", "--resume", "sid", "--model", "m", "--", prompt,
    ]  # fmt: skip
    assert launcher.build_argv(launcher.RESUME_TEMPLATES["pi"], prompt, "sid", 7) == expected["pi"]
    assert launcher.build_argv(launcher.RESUME_TEMPLATES["codex"], prompt, "sid", 7, ["-m", "m"]) == [
        "codex", "resume", "--approve-for-me", "sid", "-m", "m", "--", prompt,
    ]  # fmt: skip
    assert launcher.build_argv(launcher.RUN_TEMPLATES["opencode"], prompt, "sid", 7, ["-m", "x"]) == [
        "opencode", f"--prompt={prompt}", "-m", "x",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("cli", "screen", "blocked"),
    [
        ("claude", "Quick safety check\n   Yes, I Trust This Folder", True),
        ("claude", "Welcome back! >", False),
        ("pi", "Yes, I trust this folder", False),
        (None, "Yes, I trust this folder", False),
    ],
)
def test_blocked_screens(cli, screen, blocked):
    assert (launcher.blocked(cli, screen) is not None) == blocked
