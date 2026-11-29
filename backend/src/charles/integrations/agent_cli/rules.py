"""The options each agent CLI takes: which CLIs Charles starts, and how a model, effort and tool rules are cleaned."""

from collections.abc import Sequence
import re

from charles.core.exceptions import DomainValidationError
from charles.integrations.agent_cli import launcher
from charles.integrations.agent_cli import models

# What an inbox item's prompt needs to finish its job headless: run the checks, push, write to the providers
# (JSON bodies go in ~/.charles/runs/), leave a choice to the user in Charles (``charles propose``), and say a
# review found nothing to report (``charles review-clean``: the inbox then offers Approve). Without
# these, claude's auto-mode classifier may refuse the push or the replies, and the run ends with the fix only on
# this machine. An agent's own rules replace them. The providers' own rules (``glab api``, ``gh api``) are added
# for the providers turned on when the run is queued: a CLI login you did not turn on in Charles is never granted.
INBOX_RUN_TOOLS: tuple[str, ...] = (
    "Bash(git:*)",
    "Bash(jq:*)",
    "Bash(make:*)",
    "Bash(uv:*)",
    "Bash(npm:*)",
    "Bash(npx:*)",
    "Bash(charles propose:*)",
    "Bash(charles proposal:*)",
    "Bash(charles review-clean:*)",
    "Edit(~/.charles/runs/**)",
)
ALLOWED_TOOLS_MAX = 50
ALLOWED_TOOL_LEN = 200
# The reasoning effort levels each CLI accepts, from lowest to highest.
EFFORT_LEVELS: dict[str, tuple[str, ...]] = {
    "claude": ("low", "medium", "high", "xhigh", "max"),
    "opencode": ("minimal", "low", "medium", "high", "max"),
    "pi": ("off", "minimal", "low", "medium", "high", "xhigh", "max"),
    "codex": ("low", "medium", "high", "xhigh", "max", "ultra"),
}
# opencode variants depend on the model's provider, codex levels on the model: their levels are suggestions, any
# word is accepted.
OPEN_EFFORT = frozenset({"opencode", "codex"})
EFFORT_MAX = 32
_EFFORT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def default_allowed_tools(cli: str, provider_tools: Sequence[str] = ()) -> list[str]:
    """The rules a run needs to publish its work, for a CLI with permission prompts; none otherwise.

    ``provider_tools``: the rules of the providers turned on (see ``catalog.run_tools``), after ``git``.
    """
    if cli not in launcher.ALLOWED_TOOLS_FLAG:
        return []
    return list(dict.fromkeys([INBOX_RUN_TOOLS[0], *provider_tools, *INBOX_RUN_TOOLS[1:]]))


def inbox_allowed_tools(cli: str, source_item_id: int | None, provider_tools: Sequence[str] = ()) -> list[str]:
    """Default rules for a run started from an inbox item (see ``default_allowed_tools``)."""
    return default_allowed_tools(cli, provider_tools) if source_item_id is not None else []


def clean_allowed_tools(values: list[str] | None) -> list[str]:
    """Strip and de-duplicate permission rules such as ``Bash(git:*)`` or ``Edit(~/.charles/**)``.

    Raises:
        DomainValidationError: Too many rules, or one that is too long, starts with ``-`` or holds a comma
            or a line break (the CLI reads a single comma-separated argument).
    """
    rules: list[str] = []
    for raw in values or []:
        rule = raw.strip()
        if not rule or rule in rules:
            continue
        if len(rule) > ALLOWED_TOOL_LEN or rule.startswith("-") or any(c in rule for c in ",\n\r"):
            raise DomainValidationError(f"Invalid allowed command {rule[:40]!r}: no commas, line breaks or leading '-'")
        rules.append(rule)
    if len(rules) > ALLOWED_TOOLS_MAX:
        raise DomainValidationError(f"At most {ALLOWED_TOOLS_MAX} allowed commands")
    return rules


def clean_effort(cli: str, value: str | None) -> str | None:
    """Strip an effort level; blank means the CLI's default (``None``). It must be one the CLI accepts.

    Raises:
        DomainValidationError: Not a level of ``cli`` (or, for a CLI with open levels, not a plain word).
    """
    effort = (value or "").strip()
    if not effort:
        return None
    if cli in OPEN_EFFORT:
        if len(effort) > EFFORT_MAX or not _EFFORT.fullmatch(effort):
            raise DomainValidationError(f"Invalid effort {effort!r}: one word, not starting with '-'")
        return effort
    levels = EFFORT_LEVELS.get(cli, ())
    if effort not in levels:
        raise DomainValidationError(f"{cli} takes effort {', '.join(levels) or 'none'}, not {effort!r}")
    return effort


class AgentCliRules:
    """The rules of the CLIs Charles can start (``CliRules`` of the agents domain, ``RunRules`` of the tasks one)."""

    def check_cli(self, cli: str) -> None:
        """Raise ``DomainValidationError`` for a CLI Charles cannot start."""
        if cli not in launcher.RUN_TEMPLATES:
            raise DomainValidationError(f"Charles can start: {', '.join(launcher.RUN_TEMPLATES)}")

    def clean_model(self, model: str | None) -> str | None:
        """See :func:`charles.integrations.agent_cli.models.clean`."""
        return models.clean(model)

    def clean_effort(self, cli: str, effort: str | None) -> str | None:
        """See :func:`clean_effort`."""
        return clean_effort(cli, effort)

    def clean_allowed_tools(self, tools: Sequence[str]) -> list[str]:
        """See :func:`clean_allowed_tools`."""
        return clean_allowed_tools(list(tools))


AGENT_CLI_RULES = AgentCliRules()
