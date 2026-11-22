import pytest

from charles.core.exceptions import DomainValidationError
from charles.integrations.agent_cli import rules as cli_rules


def test_clean_allowed_tools():
    assert cli_rules.clean_allowed_tools([" Bash(git:*) ", "", "Bash(git:*)", "Read"]) == ["Bash(git:*)", "Read"]
    assert cli_rules.clean_allowed_tools(None) == []
    for bad in (["a,b"], ["-x"], ["line\nbreak"], ["x" * 201], [f"T{i}" for i in range(51)]):
        with pytest.raises(DomainValidationError):
            cli_rules.clean_allowed_tools(bad)


def test_effort_levels_per_cli():
    assert cli_rules.clean_effort("claude", " high ") == "high"
    assert cli_rules.clean_effort("claude", "  ") is None
    assert cli_rules.clean_effort("opencode", "thinking-64k") == "thinking-64k"  # provider-specific variant
    for cli, bad in (("claude", "off"), ("pi", "huge"), ("opencode", "-x"), ("opencode", "a b"), ("fake", "low")):
        with pytest.raises(DomainValidationError):
            cli_rules.clean_effort(cli, bad)


def test_default_tools_only_for_a_cli_with_permission_prompts():
    assert cli_rules.default_allowed_tools("claude") == list(cli_rules.INBOX_RUN_TOOLS)
    assert cli_rules.default_allowed_tools("pi") == []
    assert cli_rules.inbox_allowed_tools("claude", None) == []
    assert cli_rules.inbox_allowed_tools("claude", 3) == list(cli_rules.INBOX_RUN_TOOLS)
