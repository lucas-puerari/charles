"""The argv of each agent CLI Charles starts (in tmux, by the runner) and its flags.

Placeholders are whole argv elements or substrings; never a shell. The tables below are read at call time,
so tests may add a CLI to them.
"""

from collections.abc import Callable
import os
from pathlib import Path
import subprocess  # ruff: ignore[suspicious-subprocess-import]

from charles.integrations.agent_cli import trust

PROMPT, SESSION_ID, RUN_ID = "<prompt>", "<session_id>", "<run_id>"

# Invocation per CLI: the CLI's own TUI in a terminal Charles can type into (``charles.integrations.tmux``),
# given the prompt as its first message. opencode's TUI takes the prompt as a flag value: written as one
# ``--prompt=<prompt>`` argument, a prompt that starts with ``-`` is still read as the value.
# claude runs in auto mode: its classifier approves safe actions itself; an agent's allowed tools
# (``--allowedTools``) are approved on top of it, without the classifier. codex runs with ``--approve-for-me``: in
# its workspace-write sandbox, its own reviewer approves (or refuses) what would otherwise ask the user.
RUN_TEMPLATES: dict[str, list[str]] = {
    "claude": ["claude", "--permission-mode", "auto", "--session-id", SESSION_ID, "--", PROMPT],
    "opencode": ["opencode", f"--prompt={PROMPT}"],
    "pi": ["pi", "--session-id", SESSION_ID, "--", PROMPT],
    "codex": ["codex", "--approve-for-me", "--", PROMPT],
}
# Continuation of an existing CLI session (same id, same folder): a run that acts on the user's answer to a
# proposal. CLIs without one start a new session that gets the proposal as context. pi continues the session with
# that id in the same folder. codex and opencode take no id at start: Charles learns their run's session from the
# run's terminal (see ``LiveSession.run_id``), then resumes it by that id. opencode ignores ``--prompt`` when it
# resumes a session (checked on 1.18), so a template without ``PROMPT`` has the prompt typed into the TUI once it
# shows ``READY_MARK`` (see ``tasks.service.runner``).
RESUME_TEMPLATES: dict[str, list[str]] = {
    "claude": ["claude", "--permission-mode", "auto", "--resume", SESSION_ID, "--", PROMPT],
    "pi": ["pi", "--session-id", SESSION_ID, "--", PROMPT],
    "codex": ["codex", "resume", "--approve-for-me", SESSION_ID, "--", PROMPT],
    "opencode": ["opencode", f"--session={SESSION_ID}"],
}
# What a CLI's TUI shows once it takes input, for a prompt typed into it (opencode's footer hint).
READY_MARK: dict[str, str] = {"opencode": "ctrl+p"}
# Screens on which a CLI waits for the person before its session even starts, and what to tell them. claude asks
# whether to trust a folder it has not seen: Charles marks each run's repository trusted first (``prepare_folder``),
# so it shows only when that failed (the log says why); the run fails rather than answer the screen.
_UNTRUSTED = (
    "Claude Code asks whether to trust the run's folder. Open the repository once with `claude` in a terminal, "
    'answer "Yes, I trust this folder", then run again.'
)
BLOCKING_SCREENS: dict[str, tuple[tuple[str, str], ...]] = {
    "claude": (("trust this folder", _UNTRUSTED),),
}
# What a CLI needs done to a run's folder before it starts there: claude, the folder trusted (``trust``).
PREPARE_FOLDER: dict[str, Callable[[str], None]] = {"claude": trust.trust}
# Tells the agent which run it is, so ``charles propose`` can link a proposal to the session to resume.
RUN_ENV = "CHARLES_RUN_ID"
# Variables a CLI's runs get on top of ``RUN_ENV``. claude moves a Bash call that runs over two minutes to the
# background and goes idle until it ends: Charles would read the idle session as a finished turn and close it,
# killing the call. Without background tasks the call stays in the turn. pi and opencode have no such move.
CLI_ENV: dict[str, dict[str, str]] = {"claude": {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}}
# Flag that picks the model, followed by the model id as its own argument. No model: the CLI's default.
MODEL_FLAG: dict[str, str] = {"claude": "--model", "opencode": "-m", "pi": "--model", "codex": "-m"}
# Flag that sets the reasoning effort, and its value (``{}``: the level). No effort: the CLI's default. codex has no
# flag of its own: a config override sets it (the level is one plain word, so the TOML string needs no escaping).
EFFORT_FLAG: dict[str, str] = {"claude": "--effort", "opencode": "--variant", "pi": "--thinking", "codex": "-c"}
EFFORT_VALUE: dict[str, str] = {"codex": 'model_reasoning_effort="{}"'}
# Flag that pre-approves tools, so a run does not stop to ask for them. Only claude takes rules; pi and opencode runs
# do not stop for permissions, and codex's reviewer answers them (``--approve-for-me``).
ALLOWED_TOOLS_FLAG: dict[str, str] = {"claude": "--allowedTools"}
# Charles' own CLI, which every run may call to leave a decision to the user (``charles propose``): approved on top
# of any rules, so an agent with its own rules, or a scheduled run, can still propose instead of guessing.
CHARLES_TOOLS: tuple[str, ...] = ("Bash(charles propose:*)", "Bash(charles proposal:*)")


def prepare_folder(cli: str, workdir: str) -> None:
    """Make ``workdir`` ready for ``cli`` to start in (``PREPARE_FOLDER``); nothing for a CLI that needs nothing."""
    if prepare := PREPARE_FOLDER.get(cli):
        prepare(workdir)


def run_env(cli: str, run_id: int) -> dict[str, str]:
    """The variables a run of ``cli`` starts with."""
    return {**CLI_ENV.get(cli, {}), RUN_ENV: str(run_id)}


def build_argv(
    template: list[str], prompt: str, session_id: str, run_id: int, model_args: list[str] | None = None
) -> list[str]:
    """Fill a template, placing extra flags before ``--`` so the prompt cannot be parsed as an option.

    The prompt goes in last, so a prompt that mentions a placeholder is never filled itself.
    """
    argv = [
        part.replace(SESSION_ID, session_id).replace(RUN_ID, str(run_id)).replace(PROMPT, prompt) for part in template
    ]
    if "--" in template:
        end_of_options = template.index("--")
        return [*argv[:end_of_options], *(model_args or []), *argv[end_of_options:]]
    return [*argv, *(model_args or [])]


def model_args(cli: str | None, model: str | None) -> list[str]:
    """``[flag, model]`` for the CLI, or nothing without a model (or a flag for that CLI)."""
    flag = MODEL_FLAG.get(cli or "")
    return [flag, model] if flag and model else []


def effort_args(cli: str | None, effort: str | None) -> list[str]:
    """``[flag, level]`` for the CLI, or nothing without an effort (or a flag for that CLI)."""
    flag = EFFORT_FLAG.get(cli or "")
    return [flag, EFFORT_VALUE.get(cli or "", "{}").format(effort)] if flag and effort else []


def allowed_tools_args(cli: str | None, tools: list[str] | None) -> list[str]:
    """``[flag, "rule,rule"]`` for a CLI with permission prompts (its rules and Charles' own), else nothing."""
    flag = ALLOWED_TOOLS_FLAG.get(cli or "")
    return [flag, ",".join(dict.fromkeys([*(tools or []), *CHARLES_TOOLS]))] if flag else []


def still_running(pid: int, cli: str | None) -> bool:
    """Is ``pid`` alive and still a process of ``cli`` (a pid is reused once its process ends)?

    That CLI's binary names its first or second argument (``node /usr/local/bin/pi``; native claude runs from
    ``.../claude/versions/<version>``). When Charles cannot tell (no ``ps``, a CLI it does not know), it counts as
    running: the caller then leaves it, and its folder, alone.
    """
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass  # alive, owned by someone else: ``ps`` tells what it is
    template = RUN_TEMPLATES.get(cli or "")
    if template is None:
        return True
    try:
        out = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            ["/bin/ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=3, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return True
    binary = Path(template[0]).name
    return any(binary in Path(arg).parts for arg in out.stdout.split()[:2])


def blocked(cli: str | None, screen: str) -> str | None:
    """Why ``cli`` cannot go on from ``screen`` without the person (:data:`BLOCKING_SCREENS`); ``None``: it can."""
    folded = screen.casefold()
    return next((why for mark, why in BLOCKING_SCREENS.get(cli or "", ()) if mark in folded), None)
