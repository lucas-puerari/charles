"""Polling services on SQLite: CLI status refresh, sync and reconcile, errors, pacing by the rate limits."""

import pytest
from sqlalchemy import select

from charles.app import sync
from charles.app.bootstrap import bootstrap
from charles.integrations import ratelimit
from charles.integrations.ratelimit import Limit
from charles.integrations.ratelimit import RateLimiter
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.providers import views
from charles.modules.providers.domain.commands import RegisterCatalogProviders
from tests.conftest import CLI_STATE
from tests.conftest import FAKE_ITEMS
from tests.conftest import FakeIntegration
from tests.conftest import fake_detector
from tests.conftest import fake_factory


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse]
def _restore():
    before = ratelimit.limiter()
    yield
    ratelimit.configure(before)


@pytest.fixture
def bus(database):
    return bootstrap(database)


def provider(database, kind="gitlab"):
    with database.session() as db:
        return views.find_provider(db, kind)


class TestSync:
    def ready(self, database, bus, kind="gitlab", enabled=True, config=None):
        bus.handle(RegisterCatalogProviders())
        sync.refresh_status(database, bus, kind, fake_detector)
        with database.session() as db:
            row = views.find_provider(db, kind)
            row.enabled, row.config = enabled, config or {}

    def items(self, database):
        with database.session() as db:
            return {
                i.fingerprint.split(":", 1)[1]: (i.state, i.payload.get("closed_by"))
                for i in db.scalars(select(AttentionItem))
            }

    def test_reconcile_lifecycle(self, database, bus):
        self.ready(database, bus)
        FAKE_ITEMS["gitlab"] = [
            {"kind": "review_requested", "ref": "g/p!1", "title": "A"},
            {"kind": "checks_failed", "ref": "g/p!2", "title": "B"},
        ]
        assert sync.sync_provider(database, bus, "gitlab", fake_factory) == 2
        assert sync.sync_provider(database, bus, "gitlab", fake_factory) == 0
        with database.session() as db:
            item = next(i for i in db.scalars(select(AttentionItem)) if i.kind == "review_requested")
            item.state, item.payload = "done", {**item.payload, "closed_by": "user"}
        FAKE_ITEMS["gitlab"] = [{"kind": "review_requested", "ref": "g/p!1", "title": "A"}]
        sync.sync_provider(database, bus, "gitlab", fake_factory)
        assert self.items(database) == {
            "review_requested:g/p!1": ("done", "user"),
            "checks_failed:g/p!2": ("done", "source"),
        }
        FAKE_ITEMS["gitlab"].append({"kind": "checks_failed", "ref": "g/p!2", "title": "B"})
        sync.sync_provider(database, bus, "gitlab", fake_factory)
        assert self.items(database)["checks_failed:g/p!2"][0] == "open"

    def test_errors_are_recorded(self, database, bus):
        self.ready(database, bus, config={"fail": True})
        assert sync.sync_provider(database, bus, "gitlab", fake_factory) == 0
        assert "500" in provider(database).last_error

    def test_interrupted_is_not_a_failure(self, database, bus):
        self.ready(database, bus, config={"fail": "interrupted"})
        assert sync.sync_provider(database, bus, "gitlab", fake_factory) == 0
        assert provider(database).last_error is None

    def test_not_ready_or_disabled_is_skipped(self, database, bus):
        bus.handle(RegisterCatalogProviders())
        assert sync.sync_provider(database, bus, "gitlab", fake_factory) == 0  # never checked
        self.ready(database, bus, enabled=False)
        assert sync.sync_provider(database, bus, "gitlab", fake_factory) == 0
        assert sync.sync_provider(database, bus, "unknown", fake_factory) == 0
        self.ready(database, bus, kind="notion_tasks")
        assert provider(database, "notion_tasks").config_problem().startswith("Choose")
        assert sync.sync_provider(database, bus, "notion_tasks", fake_factory) == 0

    def test_due_and_stale_status(self, database, bus):
        self.ready(database, bus)
        FAKE_ITEMS["gitlab"] = [{"kind": "issue_assigned", "ref": "g/p!9", "title": "I"}]
        assert sync.sync_due(database, bus, fake_factory) == 1
        assert sync.sync_due(database, bus, fake_factory) == 0  # not due yet
        checked = []
        sync.refresh_stale_status(database, bus, lambda k, c: checked.append(k) or fake_detector(k, c))
        assert set(checked) == {"github", "notion_tasks", "notion_docs"}  # gitlab's status is fresh
        CLI_STATE["gitlab"] = {"checked_at": "2000-01-01T00:00:00+00:00"}
        sync.refresh_status(database, bus, "gitlab", fake_detector)
        sync.refresh_stale_status(database, bus, lambda k, c: checked.append(k) or fake_detector(k, c))
        assert checked.count("gitlab") == 1

    def test_deleted_during_sync(self, database, bus):
        self.ready(database, bus)

        def vanish(kind, config):
            with database.session() as db:
                db.delete(views.find_provider(db, kind))
            return fake_factory(kind, config)

        assert sync.sync_provider(database, bus, "gitlab", vanish) == 0
        self.ready(database, bus, config={"fail": True})
        assert sync.sync_provider(database, bus, "gitlab", vanish) == 0
        sync.refresh_status(database, bus, "gone", lambda _k, _c: {})


def _enable_gitlab(database, bus):
    bus.handle(RegisterCatalogProviders())
    sync.refresh_status(database, bus, "gitlab", fake_detector)
    with database.session() as db:
        views.find_provider(db, "gitlab").enabled = True


def test_sync_stops_and_keeps_items(database, bus):
    _enable_gitlab(database, bus)
    FAKE_ITEMS["gitlab"] = [{"kind": "review_requested", "ref": "g/a!1", "title": "A"}]
    assert sync.sync_provider(database, bus, "gitlab", _counting_factory) == 1
    ratelimit.configure(RateLimiter({"gitlab": Limit(1, 3600)}))
    assert sync.sync_provider(database, bus, "gitlab", _counting_factory) == 0
    assert sync.sync_provider(database, bus, "gitlab", _counting_factory) == 0
    assert "rate limit reached" in provider(database).last_error
    with database.session() as db:
        assert [i.state for i in db.scalars(select(AttentionItem))] == ["open"]  # not closed by a refused sync


def test_background_sync_waits_instead_of_failing(database, bus):
    slept = []
    ratelimit.configure(RateLimiter({"gitlab": Limit(1, 3600)}, sleep=lambda s: slept.append(s) or _expire(s)))
    bus.handle(RegisterCatalogProviders())
    sync.refresh_stale_status(database, bus, fake_detector)
    with database.session() as db:
        views.find_provider(db, "gitlab").enabled = True
    FAKE_ITEMS["gitlab"] = [{"kind": "review_requested", "ref": "g/a!1", "title": "A"}]
    ratelimit.limiter().acquire("gitlab")  # the window is full when the sync starts
    assert sync.sync_due(database, bus, _counting_factory) == 1
    assert slept
    assert provider(database).last_error is None


def _expire(_seconds):
    """Make the waited-for slot free: drop the oldest call of every bucket."""
    for window in ratelimit.limiter()._calls.values():
        if window:
            window.popleft()


def _counting_factory(kind, config):
    class Counting(FakeIntegration):
        def fetch(self):
            ratelimit.check()
            return super().fetch()

    return Counting(kind, config)
