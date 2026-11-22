"""Provider aggregate: readiness, settings, switching on and off, poll results."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from charles.core.exceptions import InvalidOperationError
from charles.modules.providers.domain.events import ProviderSwitched
from charles.modules.providers.domain.events import ProviderSynced
from charles.modules.providers.domain.events import ProviderSyncFailed
from charles.modules.providers.domain.model import DEFAULT_POLL
from charles.modules.providers.domain.model import Provider

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
READY = {"installed": True, "authenticated": True}


def provider(kind="gitlab", **fields):
    return Provider(kind=kind, created_at=AT, **fields)


def test_register_is_off_and_never_checked():
    row = Provider.register("gitlab", AT)
    assert (row.kind, row.enabled, row.poll_seconds, row.config, row.status) == ("gitlab", False, DEFAULT_POLL, {}, {})
    assert (row.id, row.last_sync_at, row.last_error, row.events) == (None, None, None, [])


def test_runtime_config_prefers_saved_values():
    row = provider(config={"host": "mine", "x": ""}, status={"host": "detected", "user_id": "u"})
    assert row.runtime_config() == {"host": "mine", "user_id": "u"}


def test_config_problem_and_readiness():
    tasks = provider("notion_tasks", status=READY)
    assert tasks.config_problem() == "Choose the task database and the statuses to follow"
    tasks.config = {"source_id": "ds", "statuses": ["Doing"]}
    assert tasks.config_problem() == "Choose the property that says who a task is assigned to"
    assert not tasks.is_ready()
    tasks.config |= {"assignee_property": "Owner"}
    assert tasks.config_problem() is None
    assert tasks.is_ready()
    assert not tasks.is_active()  # ready, but off
    tasks.enabled = True
    assert tasks.is_active()
    docs = provider("notion_docs", status=READY)
    assert docs.config_problem() == "Choose the root page of the documentation"
    assert not provider(status={"installed": True}).is_ready()


def test_status_is_stale_after_the_ttl():
    assert provider().status_is_stale(AT)  # never checked
    fresh = provider(status={"checked_at": AT.isoformat()})
    assert not fresh.status_is_stale(AT + timedelta(minutes=9))
    assert fresh.status_is_stale(AT + timedelta(minutes=10))


def test_due_when_active_and_the_interval_elapsed():
    row = provider(status=READY, enabled=True, poll_seconds=60)
    assert row.is_due(AT)  # never polled
    row.last_sync_at = AT.replace(tzinfo=None)  # as SQLite returns it
    assert not row.is_due(AT + timedelta(seconds=59))
    assert row.is_due(AT + timedelta(seconds=60))
    row.enabled = False
    assert not row.is_due(AT + timedelta(days=1))


def test_configure_merges_and_says_when_the_host_changed():
    row = provider(config={"host": "a.example"})
    assert not row.configure(config=None, poll_seconds=None)
    assert row.configure(config={"host": "b.example"}, poll_seconds=600)
    assert (row.config, row.poll_seconds) == ({"host": "b.example"}, 600)
    assert not row.configure(config={"host": "b.example"}, poll_seconds=None)
    with pytest.raises(InvalidOperationError, match="Unknown settings for gitlab: a, token"):
        row.configure(config={"token": "x", "a": 1}, poll_seconds=30)
    assert (row.config, row.poll_seconds) == ({"host": "b.example"}, 600)  # nothing changed


@pytest.mark.parametrize(
    ("kind", "status", "reason"),
    [
        ("gitlab", {}, "Install glab first (brew install glab)"),
        ("gitlab", {"installed": True}, "Log in with glab first (glab auth login --hostname <host>)"),
        ("notion_docs", READY, "Choose the root page of the documentation"),
    ],
)
def test_cannot_switch_on_until_ready(kind, status, reason):
    row = provider(kind, status=status)
    with pytest.raises(InvalidOperationError) as err:
        row.switch(enabled=True)
    assert err.value.message == reason
    assert (row.enabled, row.events) == (False, [])


def test_switch_clears_the_last_error():
    row = provider(status=READY, last_error="boom")
    row.switch(enabled=True)
    assert (row.enabled, row.last_error) == (True, None)
    row.last_error = "again"
    row.switch(enabled=False)  # turning off never needs the CLI
    assert (row.enabled, row.last_error) == (False, None)
    assert row.events == [ProviderSwitched("gitlab", enabled=True), ProviderSwitched("gitlab", enabled=False)]


def test_poll_results():
    row = provider()
    row.sync_failed("x" * 600, AT)
    assert (len(row.last_error), row.last_sync_at) == (500, AT)
    later = AT + timedelta(minutes=5)
    row.synced(later)
    assert (row.last_error, row.last_sync_at) == (None, later)
    assert row.events == [ProviderSyncFailed("gitlab", "x" * 500), ProviderSynced("gitlab", later)]
