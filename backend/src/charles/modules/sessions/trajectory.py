"""Trajectories: a session's conversation as a short sequence of typed steps, and what many runs' steps share.

Derived from the conversation when asked for and never stored. Only the steps of a transcript that has not changed
since are remembered, in a bounded in-process map; opencode sessions (a database written through a WAL) are read
each time, like their conversation.
"""

from __future__ import annotations

from collections import Counter
from collections import OrderedDict
from collections import defaultdict
from collections import deque
from dataclasses import dataclass
from dataclasses import field
import itertools
import json
from pathlib import Path
import re
from statistics import median
from threading import Lock
from typing import TYPE_CHECKING
from typing import Literal

from charles.modules.sessions.service.ingest import conversation

if TYPE_CHECKING:
    from collections.abc import Callable
    from collections.abc import Iterable
    from collections.abc import Sequence
    from datetime import datetime

    from charles.modules.sessions.service import archive
    from charles.modules.sessions.service.ingest.conversation import Entry

Category = Literal["prompt", "read", "edit", "test", "git", "provider", "shell", "agent", "other"]

MEMO_SIZE = 4096
TOP_SIGNATURES = 15
RECENT_RUNS = 60
MAX_STEPS = 400
"""Steps kept of one run for display: the counts use them all."""
SIGNATURE_MAX = 120
FIX_LOOP_CYCLES = 3
"""Edit-then-check cycles from which a run counts as a fix loop."""

_READ_TOOLS = frozenset({"read", "grep", "glob", "ls", "list", "codesearch", "webfetch", "websearch", "web_search"})
_EDIT_TOOLS = frozenset({"edit", "write", "multiedit", "notebookedit", "apply_patch"})
_SHELL_TOOLS = frozenset({"bash", "shell", "exec", "exec_command"})
_AGENT_TOOLS = frozenset({"task", "agent"})
# Bookkeeping, not work: the task list, tool discovery.
_SKIPPED_TOOLS = frozenset({"todowrite", "todoread", "update_plan", "toolsearch", "taskcreate", "taskupdate"})
# Programs whose subcommand says what they do, so a label keeps both ("git push", "glab api").
_TWO_WORD = frozenset({"git", "glab", "gh", "ntn", "charles", "make", "uv", "npm", "pnpm", "yarn", "docker", "gcloud"})
_PROVIDERS = frozenset({"glab", "gh", "ntn", "charles"})
_READERS = frozenset({"cat", "head", "tail", "ls", "find", "grep", "rg", "wc", "tree", "pwd", "which", "test", "["})
_GIT_WRITES = frozenset({"commit", "push", "merge", "rebase", "pull", "cherry-pick", "reset", "stash", "checkout"})
_CHECKS = re.compile(
    r"\b(pytest|vitest|jest|mypy|ruff|eslint|tsc|cargo test|go test|make \S*(check|test|lint)\S*"
    r"|(npm|pnpm|yarn) (run )?(test|lint|check|typecheck))\b"
)
_CODEX_CMD = re.compile(r"""\bcmd\s*:\s*"((?:[^"\\]|\\.)*)\"""")
_CD_PREFIX = re.compile(r"^\s*cd\s+[^;&|]+(?:&&|;)\s*")
_ENV_PREFIX = re.compile(r"^\s*[A-Za-z_][A-Za-z0-9_]*=\S*\s+")
_EXIT_LINE = re.compile(r"^(?:Exit code|Process exited with code)\s*:?\s*(\d+)$")
# A line that reads as the error rather than as output the command printed before failing.
_ERROR_WORDS = re.compile(
    r"error|denied|not found|no such|does not exist|fatal|failed|invalid|cannot|can't|unable|refused|timed out"
    r"|exception|usage:",
    re.IGNORECASE,
)
_TAGS = re.compile(r"</?[a-z_]+>")
# A command that opens with shell syntax rather than a program: a loop, a condition, a group, a function definition.
_SCRIPT_HEADS = frozenset({"for", "while", "until", "if", "case", "{", "(", "function"})
_EXIT_ONE = re.compile(r"^Exit code\s*:?\s*1\b")
_NORMALIZE = (
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"(?:~|\.{1,2})?/[\w.@+\-/]+"), "<path>"),
    (re.compile(r"\b[0-9a-f]{7,}\b"), "<id>"),
    (re.compile(r"\d+"), "N"),
)


@dataclass(frozen=True)
class Step:
    """One step of a trajectory: what it was, whether it failed and, when it did, the failure's signature."""

    category: Category
    failed: bool = False
    signature: str | None = None


# ------------------------------------------------------------------------------------------------ steps


def _command(text: str) -> str:
    """The shell command a tool call ran: its ``command`` or ``cmd`` argument, or the one a codex script runs."""
    try:
        args = json.loads(text)
    except ValueError:
        args = None
    if isinstance(args, dict):
        value = args.get("command", args.get("cmd"))
        if isinstance(value, list):
            return " ".join(str(v) for v in value)
        if isinstance(value, str):
            return value
    found = _CODEX_CMD.search(text)
    return found.group(1) if found else text


def _program(command: str) -> list[str]:
    """The command's first words, without leading ``cd …&&`` and variable assignments."""
    rest = command
    while True:
        stripped = _ENV_PREFIX.sub("", _CD_PREFIX.sub("", rest, count=1), count=1)
        if stripped == rest:
            break
        rest = stripped
    words = rest.split()
    if not words:
        return []
    words[0] = words[0].rsplit("/", 1)[-1]
    return words


def _shell(command: str) -> tuple[Category, str]:
    """A shell command's category and label (its program, and subcommand when that says what it does)."""
    words = _program(command)
    head = words[0] if words else "shell"
    if head in _SCRIPT_HEADS or head.endswith(("()", "(){")):
        return ("test" if _CHECKS.search(command) else "shell"), "script"
    label = " ".join(words[:2]) if head in _TWO_WORD and len(words) > 1 else head
    if _CHECKS.search(command):
        return "test", label
    if head == "git":
        return ("git" if len(words) > 1 and words[1] in _GIT_WRITES else "read"), label
    if head in _PROVIDERS:
        return "provider", label
    if head in _READERS:
        return "read", label
    return "shell", label


def _classify(entry: Entry) -> tuple[Category, str] | None:
    """A tool call's category and label; ``None`` for bookkeeping that is not a step."""
    tool = (entry.tool or "").lower()
    if tool in _SKIPPED_TOOLS:
        return None
    if tool in _SHELL_TOOLS:
        return _shell(_command(entry.text))
    if tool in _READ_TOOLS:
        return "read", tool
    if tool in _EDIT_TOOLS:
        return "edit", tool
    if tool in _AGENT_TOOLS:
        return "agent", tool
    return "other", tool or "tool"


def _error_line(output: str) -> str:
    """The line of a failure's output that says what went wrong, normalized; its exit code when none does.

    A traceback's last line is its exception; otherwise the first line that reads as an error, else the first line
    of a tool's own message. A shell command's output is what it printed before failing, so without an error line its
    exit code is the signature.
    """
    lines = [_TAGS.sub("", line).strip() for line in output.splitlines()]
    lines = [line for line in lines if line]
    exit_code = next((m.group(1) for m in map(_EXIT_LINE.match, lines[:1]) if m), None)
    body = [line for line in lines if not _EXIT_LINE.match(line)]
    if any(line.startswith("Traceback") for line in body):
        line = body[-1]
    elif found := next((line for line in body if _ERROR_WORDS.search(line)), None):
        line = found
    elif exit_code is not None:
        return f"exit {exit_code}"
    elif body:
        line = body[0]
    else:
        return "no output"
    for pattern, placeholder in _NORMALIZE:
        line = pattern.sub(placeholder, line)
    return line


def signature(label: str, output: str) -> str:
    """A failure's signature: its label and what went wrong, with what varies between runs replaced, capped."""
    text = f"{label}: {_error_line(output)}"
    return text if len(text) <= SIGNATURE_MAX else text[: SIGNATURE_MAX - 1].rstrip() + "…"


def _failed(category: Category, result: Entry) -> bool:
    """Did the step fail? A lookup that only found nothing (exit code 1 of a reader) did not."""
    if not result.is_error:
        return False
    return not (category == "read" and _EXIT_ONE.match(result.text.lstrip()))


@dataclass
class _Builder:
    """Steps in order, each tool call waiting for its result by tool name (results come in call order)."""

    steps: list[Step] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    waiting: dict[str, deque[int]] = field(default_factory=lambda: defaultdict(deque))

    def call(self, entry: Entry) -> None:
        classified = _classify(entry)
        if classified is None:
            return
        self.steps.append(Step(classified[0]))
        self.labels.append(classified[1])
        self.waiting[(entry.tool or "").lower()].append(len(self.steps) - 1)

    def result(self, entry: Entry) -> None:
        queue = self.waiting.get((entry.tool or "").lower())
        if not queue:
            return
        index = queue.popleft()
        step = self.steps[index]
        if _failed(step.category, entry):
            self.steps[index] = Step(step.category, failed=True, signature=signature(self.labels[index], entry.text))


def steps(entries: Iterable[Entry]) -> tuple[Step, ...]:
    """A conversation's steps: the prompts the person typed and the tool calls, with their failures."""
    builder = _Builder()
    for entry in entries:
        if entry.kind == "user" and conversation.as_prompt(entry.text):
            builder.steps.append(Step("prompt"))
            builder.labels.append("prompt")
        elif entry.kind == "tool_call":
            builder.call(entry)
        elif entry.kind == "tool_result":
            builder.result(entry)
    return tuple(builder.steps)


_memo_lock = Lock()
_memo: OrderedDict[tuple[str, str], tuple[int, int, tuple[Step, ...]]] = OrderedDict()


def load(
    cli: str, source_path: str | None, external_id: str, opencode_db: Path, archived: archive.Source | None = None
) -> tuple[Step, ...]:
    """A session's steps, read now or remembered from when its transcript (or its archive) was last the same.

    The CLI's file comes first; once it is gone, the archive (``archived``) is read, remembered by its stamp.

    Raises:
        UnavailableError: The session's conversation cannot be read.
    """
    if cli == "opencode" or not source_path:
        read = None if archived is None else archived.read
        return steps(conversation.read_uncached(cli, source_path, external_id, opencode_db, read))
    try:
        info = Path(source_path).stat()
    except OSError as exc:
        stamp = None if archived is None else archived.stamp()
        if archived is None or stamp is None:
            raise conversation.UnavailableError("transcript not found") from exc
        return _remember((cli, f"archive:{archived.session_id}"), stamp, lambda: _archived_entries(cli, archived))
    return _remember(
        (cli, source_path),
        (info.st_size, info.st_mtime_ns),
        lambda: conversation.read_uncached(cli, source_path, external_id, opencode_db),
    )


def _archived_entries(cli: str, archived: archive.Source) -> list[conversation.Entry]:
    data = archived.read()
    if data is None:  # cleared since its stamp was read
        raise conversation.UnavailableError("transcript not found")
    return conversation.from_archive(cli, data)


def _remember(
    key: tuple[str, str], stamp: tuple[int, int], parse: Callable[[], list[conversation.Entry]]
) -> tuple[Step, ...]:
    """The steps remembered under ``key`` while ``stamp`` holds, else parsed now and remembered."""
    with _memo_lock:
        known = _memo.get(key)
    if known is not None and known[:2] == stamp:
        return known[2]
    found = steps(parse())
    with _memo_lock:
        _memo[key] = (*stamp, found)
        _memo.move_to_end(key)
        if len(_memo) > MEMO_SIZE:
            _memo.popitem(last=False)
    return found


def memo_clear() -> None:
    """Forget remembered steps (used by tests)."""
    with _memo_lock:
        _memo.clear()


# -------------------------------------------------------------------------------------------- patterns


@dataclass(frozen=True)
class TracedRun:
    """A finished run and its session's steps."""

    id: int
    title: str
    agent: str | None
    status: str
    finished_at: datetime | None
    seconds: float | None
    session_id: int
    steps: tuple[Step, ...]


@dataclass(frozen=True)
class AgentPatterns:
    """How one agent's runs went step by step.

    ``repeated_failures``: runs where the same failure came back; ``handed_back``: runs where a failure was followed
    by a prompt (someone stepped in); ``fix_loops``: runs that went through edit-then-check cycles at least
    :data:`FIX_LOOP_CYCLES` times.
    """

    agent: str
    runs: int
    median_steps: float
    steps: int
    failed_steps: int
    repeated_failures: int
    handed_back: int
    fix_loops: int


@dataclass(frozen=True)
class FailureSignature:
    """A failure seen in the period: how often, in how many runs, by which agents, and the latest run it was in."""

    signature: str
    count: int
    runs: int
    agents: list[str]
    last_run_id: int


@dataclass(frozen=True)
class RunTrajectory:
    """One run's steps, capped at :data:`MAX_STEPS` (``total`` counts them all)."""

    id: int
    title: str
    agent: str | None
    status: str
    finished_at: datetime | None
    seconds: float | None
    session_id: int
    total: int
    steps: list[Step]


@dataclass(frozen=True)
class Trajectories:
    """Patterns across the finished runs of a period; ``unreadable`` runs had no conversation to read."""

    runs: int
    unreadable: int
    by_agent: list[AgentPatterns]
    signatures: list[FailureSignature]
    recent: list[RunTrajectory]


NO_AGENT = "No agent"


def _repeated(run: Sequence[Step]) -> bool:
    counts = Counter(s.signature for s in run if s.failed)
    return any(n > 1 for n in counts.values())


def _handed_back(run: Sequence[Step]) -> bool:
    return any(a.failed and b.category == "prompt" for a, b in itertools.pairwise(run))


def _fix_cycles(run: Sequence[Step]) -> int:
    """Edits followed by a check, each counted once however many edits and checks it took."""
    cycles, edited = 0, False
    for step in run:
        if step.category == "edit":
            edited = True
        elif step.category == "test" and edited:
            cycles, edited = cycles + 1, False
    return cycles


def _agent_patterns(agent: str, runs: list[TracedRun]) -> AgentPatterns:
    return AgentPatterns(
        agent=agent,
        runs=len(runs),
        median_steps=float(median(len(r.steps) for r in runs)),
        steps=sum(len(r.steps) for r in runs),
        failed_steps=sum(s.failed for r in runs for s in r.steps),
        repeated_failures=sum(_repeated(r.steps) for r in runs),
        handed_back=sum(_handed_back(r.steps) for r in runs),
        fix_loops=sum(_fix_cycles(r.steps) >= FIX_LOOP_CYCLES for r in runs),
    )


def _signatures(runs: list[TracedRun]) -> list[FailureSignature]:
    counts: Counter[str] = Counter()
    in_runs: dict[str, set[int]] = defaultdict(set)
    agents: dict[str, set[str]] = defaultdict(set)
    last: dict[str, int] = {}
    for run in runs:
        for step in run.steps:
            if step.signature is None:
                continue
            counts[step.signature] += 1
            in_runs[step.signature].add(run.id)
            agents[step.signature].add(run.agent or NO_AGENT)
            last[step.signature] = max(last.get(step.signature, run.id), run.id)
    ranked = sorted(counts, key=lambda s: (-len(in_runs[s]), -counts[s], s))[:TOP_SIGNATURES]
    return [
        FailureSignature(
            signature=s, count=counts[s], runs=len(in_runs[s]), agents=sorted(agents[s]), last_run_id=last[s]
        )
        for s in ranked
    ]


def summarize(runs: Iterable[TracedRun], *, unreadable: int = 0) -> Trajectories:
    """Patterns across runs: per agent, the most widespread failures, and the latest runs' steps."""
    ordered = sorted(runs, key=lambda r: r.id)
    groups: dict[str, list[TracedRun]] = defaultdict(list)
    for run in ordered:
        groups[run.agent or NO_AGENT].append(run)
    by_agent = sorted(itertools.starmap(_agent_patterns, groups.items()), key=lambda p: (-p.runs, p.agent))
    recent = [
        RunTrajectory(
            id=r.id,
            title=r.title,
            agent=r.agent,
            status=r.status,
            finished_at=r.finished_at,
            seconds=r.seconds,
            session_id=r.session_id,
            total=len(r.steps),
            steps=list(r.steps[:MAX_STEPS]),
        )
        for r in reversed(ordered[-RECENT_RUNS:])
    ]
    return Trajectories(
        runs=len(ordered), unreadable=unreadable, by_agent=by_agent, signatures=_signatures(ordered), recent=recent
    )
