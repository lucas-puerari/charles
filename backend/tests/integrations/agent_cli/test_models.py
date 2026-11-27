import subprocess

import pytest

from charles.core.exceptions import DomainValidationError
from charles.integrations.agent_cli import models
from tests.conftest import add_session

OPENCODE = "opencode/big-pickle\nanthropic/claude-x\n\nwarning: something odd\n"
PI = (
    "provider        model         context  max-out\n"
    "anthropic       claude-x      1M       128K\n"
    "openai          gpt-x         400K     128K\n"
    "\n"
)
CODEX = (
    '{"models": [{"slug": "gpt-6.2-sol", "display_name": "GPT-6.2-Sol", "visibility": "list"},'
    ' {"slug": "codex-auto-review", "visibility": "hide"}, {"slug": "gpt-5.5", "visibility": "list"},'
    ' {"slug": "-x", "visibility": "list"}, {"visibility": "list"}, "odd"]}'
)


class FakeRun:
    """Stands in for subprocess.run: ``outputs[cli]`` is stdout, or an exception to raise."""

    def __init__(self, outputs):
        self.outputs, self.calls = outputs, []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        out = self.outputs[argv[0]]
        if isinstance(out, BaseException):
            raise out
        code, stdout = out if isinstance(out, tuple) else (0, out)
        return subprocess.CompletedProcess(argv, code, stdout, "boom")


@pytest.fixture
def fake_run(monkeypatch):
    fake = FakeRun({"opencode": OPENCODE, "pi": PI, "codex": CODEX})
    monkeypatch.setattr(models.cli.subprocess, "run", fake)
    return fake


def ids(response):
    assert response.status_code == 200, response.text
    return [(m["provider"], m["id"], m["label"]) for m in response.json()]


def test_clean():
    assert models.clean(None) is None
    assert models.clean("  ") is None
    assert models.clean(" opus ") == "opus"
    for bad in ("-x", "a b", "x" * 201):
        with pytest.raises(DomainValidationError):
            models.clean(bad)


def test_parsers():
    assert [m.id for m in models.parse_opencode(OPENCODE)] == ["opencode/big-pickle", "anthropic/claude-x"]
    assert models.parse_pi(PI) == [
        models.ModelOption("anthropic/claude-x", "claude-x", "anthropic"),
        models.ModelOption("openai/gpt-x", "gpt-x", "openai"),
    ]
    assert models.split_id("bare") == models.ModelOption("bare", "bare", None)
    assert models.parse_codex(CODEX) == [
        models.ModelOption("gpt-6.2-sol", "GPT-6.2-Sol", "OpenAI"),
        models.ModelOption("gpt-5.5", "gpt-5.5", "OpenAI"),
    ]
    assert models.parse_codex("not json") == []
    assert models.parse_codex("[1]") == []


def test_codex_list_plus_history(client, database, fake_run):
    add_session(database, cli="codex", external_id="a", model="gpt-old")
    assert ids(client.get("/api/runs/models", params={"cli": "codex"})) == [
        ("OpenAI", "gpt-5.5", "gpt-5.5"),
        ("OpenAI", "gpt-6.2-sol", "GPT-6.2-Sol"),
        ("OpenAI", "gpt-old", "gpt-old"),
    ]
    assert fake_run.calls[0][0] == ["codex", "debug", "models"]


def test_claude_aliases_and_history(client, database, fake_run):
    add_session(database, cli="claude", external_id="a", model="claude-opus-5-5")
    add_session(database, cli="claude", external_id="b", model="claude-opus-5-5")
    add_session(database, cli="claude", external_id="c", model=None)
    add_session(database, cli="pi", external_id="d", model="not-claude")
    assert ids(client.get("/api/runs/models", params={"cli": "claude"})) == [
        ("Aliases", "fable", "Fable (latest)"),
        ("Aliases", "haiku", "Haiku (latest)"),
        ("Aliases", "opus", "Opus (latest)"),
        ("Aliases", "sonnet", "Sonnet (latest)"),
        ("anthropic", "claude-opus-5-5", "claude-opus-5-5"),
    ]
    assert fake_run.calls == []  # claude has no list command


def test_opencode_list_plus_history(client, database, fake_run):
    add_session(database, cli="opencode", external_id="a", model="anthropic/claude-x")  # already listed
    add_session(database, cli="opencode", external_id="b", model="old-model")
    assert ids(client.get("/api/runs/models", params={"cli": "opencode"})) == [
        (None, "old-model", "old-model"),
        ("anthropic", "anthropic/claude-x", "claude-x"),
        ("opencode", "opencode/big-pickle", "big-pickle"),
    ]
    [(argv, kw)] = fake_run.calls
    assert argv == ["opencode", "models"]
    assert (kw["input"], kw["timeout"]) == ("", 30)


def test_pi_list_plus_history(client, database, fake_run):
    add_session(database, cli="pi", external_id="a", model="google/gemini-x")
    assert ids(client.get("/api/runs/models", params={"cli": "pi"})) == [
        ("anthropic", "anthropic/claude-x", "claude-x"),
        ("google", "google/gemini-x", "gemini-x"),
        ("openai", "openai/gpt-x", "gpt-x"),
    ]
    assert fake_run.calls[0][0] == ["pi", "--list-models"]


@pytest.mark.parametrize(
    "failure",
    [FileNotFoundError("pi"), subprocess.TimeoutExpired("pi", 30), PermissionError("pi"), (1, "")],
)
def test_failing_cli_falls_back_to_history(client, database, fake_run, failure):
    fake_run.outputs["pi"] = failure
    add_session(database, cli="pi", external_id="a", model="openai/gpt-x")
    assert ids(client.get("/api/runs/models", params={"cli": "pi"})) == [("openai", "openai/gpt-x", "gpt-x")]


def test_unknown_cli(client):
    response = client.get("/api/runs/models", params={"cli": "other"})
    assert response.status_code == 400
    assert response.json()["code"] == "DOMAIN_VALIDATION_ERROR"
    assert client.get("/api/runs/models").status_code == 422


def test_cache_per_cli_expires_after_ten_minutes(fake_run):
    now = [1000.0]
    catalog = models.ModelCatalog(clock=lambda: now[0])
    first = catalog.available("pi", [])
    fake_run.outputs["pi"] = FileNotFoundError("pi")
    now[0] += models.CACHE_SECONDS - 1
    assert catalog.available("pi", []) == first
    assert len(fake_run.calls) == 1
    catalog.available("opencode", [])  # cached separately
    assert len(fake_run.calls) == 2
    now[0] += 1
    assert catalog.available("pi", []) == []  # expired: listed again, and the failure is cached too
    assert catalog.available("pi", []) == []
    assert len(fake_run.calls) == 3
