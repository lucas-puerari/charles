"""A provider Charles does not ship, added from the outside: a catalog spec and an adapter, nothing else.

If this test needs an edit in a core module to pass, a provider-specific assumption crept back in.
"""

from collections.abc import Iterator
from collections.abc import Mapping
from typing import Any

from fastapi.testclient import TestClient
import pytest

from charles.app.runs import docs_page
from charles.app.settings import Settings
from charles.database.engine import Database
from charles.integrations import registry
from charles.integrations import runner as cli
from charles.integrations.adapter import Adapter
from charles.integrations.adapter import ItemRef
from charles.integrations.adapter import Presentation
from charles.integrations.base import Found
from charles.integrations.base import Integration
from charles.integrations.base import ProviderError
from charles.integrations.base import Thread
from charles.integrations.base import ThreadWording
from charles.interfaces.rest.app import create_app
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.providers.domain import catalog
from charles.modules.providers.domain.catalog import DocsContext
from charles.modules.providers.domain.catalog import ItemKind
from charles.modules.providers.domain.catalog import Requirement
from charles.modules.providers.domain.catalog import Spec
from charles.modules.providers.domain.model import Provider
from charles.modules.tasks.domain.model import Task
from tests.conftest import allow_workspace

SPEC = Spec(
    "tracker",
    "Tracker",
    "tasks",
    "trk",
    "Tickets assigned to you.",
    "brew install trk",
    "trk login",
    brand="tracker",
    bucket="tracker",
    rate_limit="2/m",
    config_keys=frozenset({"board", "wiki", "wiki_url"}),
    requirements=(Requirement(("board",), "Choose the board"),),
    workspace_keys=("board",),
    item_kinds=("ticket",),
    run_tools=("Bash(trk api:*)",),
    docs=DocsContext("wiki", "wiki_url", "the Tracker wiki, readable with the trk CLI"),
)
TICKET = ItemKind("ticket", "Ticket", "Work on it", 7, "task", "tasks")
DONE: list[tuple[str, str, str | None]] = []


class TrackerClient:
    def __init__(self, config: dict[str, Any]) -> None:
        self.board = config["board"]

    def whoami(self) -> str:
        return "me"

    def fetch(self) -> list[Found]:
        return [Found("ticket", "T-1", "Ship it", "https://tracker.example/t/1", self.board, {"state": "open"})]


class TrackerAdapter(Adapter):
    cli = "trk"
    thread_wording = ThreadWording("ticket", "Do it, then comment on the ticket.\n")

    def client(self, config: dict[str, Any]) -> Integration:
        return TrackerClient(config)

    def identify(self, config: dict[str, Any]) -> dict[str, Any]:
        if config.get("board") == "locked":
            raise ProviderError("trk is not logged in", "PROVIDER_AUTH")
        return {"account": "me@tracker"}

    def actions(self, kind: str, payload: Mapping[str, object]) -> list[str]:
        return ["close"] if kind == "ticket" and payload.get("state") == "open" else []

    def perform(self, item: ItemRef, action: str, config: dict[str, Any], *, status: str | None, text: str | None):
        if action != "close":
            super().perform(item, action, config, status=status, text=text)
        DONE.append((item.ref, action, config.get("board")))

    def statuses(self, config: dict[str, Any]) -> list[str]:
        return ["open", "closed"]

    def present(self, kind: str, ref: str, payload: Mapping[str, object]) -> Presentation:
        return Presentation(short_ref=ref, group_key=None)

    def parse_thread(self, url: str) -> Thread | None:
        if not url.startswith("https://tracker.example/t/"):
            return None
        number = url.rsplit("/", 1)[-1]
        return Thread("tracker", "board", f"T-{number}", url, f"tracker:{number}")


@pytest.fixture
def tracker(settings: Settings, database: Database, monkeypatch) -> Iterator[TestClient]:
    """The app with the real factory and detector, and the tracker registered before it starts."""
    removers = [catalog.register(SPEC, TICKET), registry.register("tracker", TrackerAdapter())]
    monkeypatch.setattr(cli, "which", lambda c: f"/bin/{c}")
    monkeypatch.setattr(cli, "version", lambda c: f"{c} 1.0")
    settings = settings.model_copy(update={"rate_limits_extra": {"tracker": "100/m"}})
    app = create_app(settings, database, run_worker=False)
    token = settings.token_path.read_text().strip()
    with TestClient(
        app, base_url=f"http://127.0.0.1:{settings.port}", headers={"Authorization": f"Bearer {token}"}
    ) as c:
        yield c
    for remove in removers:
        remove()
    DONE.clear()


def card(client: TestClient) -> dict[str, Any]:
    cats = {c["key"]: c for c in client.get("/api/providers").json()}
    return next(p for p in cats["tasks"]["providers"] if p["kind"] == "tracker")


def test_a_provider_from_the_outside_works_end_to_end(tracker, database):
    # Settings: its CLI is found and logged in, its own requirement gates it, its limit is its own.
    assert tracker.post("/api/providers/tracker/check").json()["cli_status"]["account"] == "me@tracker"
    p = card(tracker)
    assert (p["brand"], p["workspace"], p["config_problem"]) == ("tracker", None, "Choose the board")
    assert (p["rate_limit"], p["rate_env"]) == ("100/m", "CHARLES_RATE_LIMITS")
    assert tracker.patch("/api/providers/tracker", json={"config": {"color": "red"}}).status_code == 409
    on = tracker.patch("/api/providers/tracker", json={"config": {"board": "core"}, "enabled": True}).json()
    assert (on["active"], on["workspace"], on["open_items"]) == (True, "core", 1)
    with database.session() as session:
        on_id = session.query(Provider).filter_by(kind="tracker").one().id

    # Inbox: the item reads as the catalog and the adapter say, with the adapter's actions.
    [item] = tracker.get("/api/inbox").json()["items"]
    assert {k: item[k] for k in ("source_name", "brand", "kind_label", "tab", "work", "short_ref", "actions")} == {
        "source_name": "Tracker",
        "brand": "tracker",
        "kind_label": "Ticket",
        "tab": "tasks",
        "work": "task",
        "short_ref": "T-1",
        "actions": ["close"],
    }
    assert tracker.get(f"/api/inbox/{item['id']}/statuses").json() == ["open", "closed"]
    with database.session() as session:  # an item whose provider row is gone offers no statuses
        orphan = session.get(AttentionItem, item["id"])
        orphan.provider_id = None
        session.commit()
    assert tracker.get(f"/api/inbox/{item['id']}/statuses").json() == []
    with database.session() as session:
        session.get(AttentionItem, item["id"]).provider_id = on_id
        session.commit()
    assert tracker.post(f"/api/inbox/{item['id']}/actions/reopen", json={}).status_code == 400
    assert tracker.post(f"/api/inbox/{item['id']}/actions/close", json={}).status_code == 200
    assert DONE == [("T-1", "close", "core")]

    # Prompts can start sessions from its item kind.
    created = tracker.post("/api/prompts", json={"name": "Tickets", "body": "{{title}}", "use_for": "ticket"})
    assert created.status_code == 201, created.text

    # Proposals: its threads are parsed by its adapter and keep its kind.
    proposal = tracker.post(
        "/api/proposals",
        json={"url": "https://tracker.example/t/1", "title": "Which?", "reason": "r", "options": ["A", "B"]},
    ).json()
    assert (proposal["kind"], proposal["ref"], proposal["source_name"], proposal["brand"]) == (
        "tracker",
        "T-1",
        "Tracker",
        "tracker",
    )


def test_its_docs_and_tools_reach_agent_runs(tracker, database, tmp_path):
    from charles.integrations.agent_cli import rules

    tracker.post("/api/providers/tracker/check")
    tracker.patch("/api/providers/tracker", json={"config": {"board": "core", "wiki": "Wiki"}, "enabled": True})
    with database.session() as session:
        assert docs_page(session) is None  # no wiki URL yet: nothing to point at
    tracker.patch("/api/providers/tracker", json={"config": {"wiki_url": "https://tracker.example/wiki"}})
    with database.session() as session:
        assert docs_page(session) == (
            "Wiki",
            "https://tracker.example/wiki",
            "the Tracker wiki, readable with the trk CLI",
        )
    # A run from its item gets its CLI's rule, and none of a provider that is off (GitHub, GitLab here).
    [item] = tracker.get("/api/inbox").json()["items"]
    folder = tmp_path / "work"
    folder.mkdir()
    allow_workspace(database, folder)
    run = {"title": "T", "prompt": "do", "project_dir": str(folder), "cli": "claude", "source_item_id": item["id"]}
    assert tracker.post("/api/runs", json=run).status_code == 201
    with database.session() as session:
        [task] = session.query(Task).all()
    assert task.allowed_tools == ["Bash(git:*)", "Bash(trk api:*)", *rules.INBOX_RUN_TOOLS[1:]]
    assert catalog.run_tools(["tracker", "gitlab"]) == ("Bash(glab api:*)", "Bash(trk api:*)")


def test_a_failed_login_and_a_provider_that_went_away(tracker):
    tracker.patch("/api/providers/tracker", json={"config": {"board": "locked"}})
    status = tracker.post("/api/providers/tracker/check").json()["cli_status"]
    assert (status["authenticated"], status["error"]) == (False, "trk is not logged in")
    assert registry.present("gone", "ticket", "T-1", {}) == Presentation()
    assert registry.thread_wording("gone") is None  # proposals word it the generic way
    with pytest.raises(ProviderError, match="No adapter"):
        registry.adapter("gone")
    assert catalog.item_kind("gone_kind").label == "Gone kind"
