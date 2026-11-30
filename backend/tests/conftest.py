"""Shared fixtures: isolated home, database and API client."""

from collections.abc import Iterator
from pathlib import Path
import socket

from fastapi.testclient import TestClient
import pytest

from charles.app.settings import Settings
from charles.database.engine import Database
from charles.database.orm.mappers import start_mappers
from charles.integrations.agent_cli import launcher
from charles.integrations.agent_cli import trust
from charles.integrations.base import Found
from charles.integrations.base import ProviderError
from charles.integrations.tmux import client as tmux
from charles.interfaces.rest.app import create_app
from tests.utils.settings import allow_folders

start_mappers()  # the app maps the domain models in create_app; tests also open databases directly


class FakeIntegration:
    """Provider double: config["fail"] makes fetch fail ("interrupted": killed by a signal); FAKE_ITEMS[kind] is what it reports."""

    def __init__(self, kind: str, config: dict) -> None:
        self.kind, self.config = kind, config

    def whoami(self) -> str:
        return f"{self.kind}-user"

    def fetch(self) -> list[Found]:
        if self.config.get("fail") == "interrupted":
            raise ProviderError(f"{self.kind} was interrupted (SIGINT)", "PROVIDER_INTERRUPTED")
        if self.config.get("fail"):
            raise ProviderError("service returned 500")
        return [Found(**f) for f in FAKE_ITEMS.get(self.kind, [])]


FAKE_ITEMS: dict[str, list[dict]] = {}
CLI_STATE: dict[str, dict] = {}


def add_session(database, **kw):
    """Insert an agent session directly (what the registry or transcript ingest would do)."""
    from charles.modules.sessions.domain.model import AgentSession

    base = {"cli": "pi", "external_id": "s1", "status": "idle", "online": False, "turns": 0, "requests": 0}
    base |= {"origin": "charles-run"}  # shown in the console; ``origin="terminal"`` for one it hides
    base |= {"tokens_in": 0, "tokens_out": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0}
    with database.session() as db:
        row = AgentSession(**(base | kw))
        db.add(row)
        db.flush()
        return row.id


def allow_workspace(database, path):
    """Make ``path`` a workspace folder directly (tests run outside the home folder)."""
    allow_folders(database, [path])


def fake_factory(kind: str, config: dict) -> FakeIntegration:
    return FakeIntegration(kind, config)


def fake_detector(kind: str, config: dict) -> dict:
    """Ready by default; CLI_STATE[kind] overrides fields (installed, authenticated, ...)."""
    state = {
        "installed": True,
        "authenticated": True,
        "account": f"{kind}-user",
        "checked_at": "2999-01-01T00:00:00+00:00",
    }
    if kind == "gitlab":
        state |= {"hosts": ["gitlab.example"], "host": config.get("host") or "gitlab.example"}
    if kind.startswith("notion"):
        state["user_id"] = "u1"
    return state | CLI_STATE.get(kind, {})


def free_port() -> int:
    """A port nothing listens on, so tests never reach a real Charles instance."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        home=tmp_path / "home",
        claude_dir=tmp_path / "claude",
        opencode_db=tmp_path / "opencode.db",
        opencode_models=tmp_path / "opencode-models.json",
        pi_dir=tmp_path / "pi",
        codex_dir=tmp_path / "codex",
        port=free_port(),
    )


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse] - every test, or one sees the real tmux
def no_terminals(monkeypatch):
    """No test sees the tmux server of the machine: Charles' terminals are none, unless a test says otherwise."""
    monkeypatch.setattr(tmux, "panes", list)
    monkeypatch.setattr(tmux, "available", lambda: False)


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse] - every test, or one writes ~/.claude.json
def claude_config(monkeypatch, tmp_path) -> Path:
    """Claude Code's global config, where runs mark their folder trusted: a test's own, never the machine's."""
    monkeypatch.setenv(trust.CONFIG_DIR_ENV, str(tmp_path / "claude-config"))
    return tmp_path / "claude-config" / ".claude.json"


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse] - every test, or a bug spends real tokens
def no_real_agents(monkeypatch):
    """No test starts a real agent CLI (claude, opencode, pi) nor a real tmux session: either fails the test."""

    def guarded(name, argv, **_kwargs):
        if Path(argv[0]).name in launcher.RUN_TEMPLATES:
            raise AssertionError(f"a test tried to start the real {argv[0]!r}")
        raise AssertionError(f"a test tried to start a real tmux session {name!r}")

    monkeypatch.setattr(tmux, "start", guarded)


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    db = Database(settings.db_path)
    yield db
    db.dispose()


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse]
def _reset_fakes():
    yield
    FAKE_ITEMS.clear()
    CLI_STATE.clear()


@pytest.fixture
def client(settings: Settings, database: Database) -> Iterator[TestClient]:
    app = create_app(settings, database, run_worker=False, integration_factory=fake_factory, detector=fake_detector)
    token = settings.token_path.read_text().strip()
    base = f"http://127.0.0.1:{settings.port}"
    with TestClient(app, base_url=base, headers={"Authorization": f"Bearer {token}"}) as c:
        yield c


def make_prompt(client, name: str = "Triage prompt", body: str = "Triage the issues") -> int:
    """Create a prompt through the API and return its id."""
    response = client.post("/api/prompts", json={"name": name, "body": body})
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def fake_ps(argv: list[str]) -> str:
    """Process table double: pid 42 is ``pi`` and 51 is ``opencode`` in /work/proj; 44 is ``pi`` with no cwd."""
    if argv[0] == "/bin/ps":
        return " 42 /opt/bin/pi\n 43 node\n abc pi\n 44 pi\n 51 opencode\n"
    return {"42": "p42\nfcwd\nn/work/proj\n", "51": "p51\nfcwd\nn/work/proj\n"}.get(argv[3], "")
