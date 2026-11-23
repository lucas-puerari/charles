"""Dependency updates on autopilot over SQLite, with GitLab faked: who it acts for, how often, when it is off."""

from datetime import timedelta

import pytest

from charles.app import bots
from charles.app import sync
from charles.app.bootstrap import bootstrap
from charles.core import clock
from charles.integrations.base import ProviderError
from charles.integrations.gitlab.autopilot import Step
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.providers import views
from charles.modules.providers.domain.commands import RegisterCatalogProviders
from tests.conftest import fake_detector


def gitlab(database, *, config):
    """GitLab set up and on, with ``config``; its id."""
    bus = bootstrap(database)
    bus.handle(RegisterCatalogProviders())
    sync.refresh_status(database, bus, "gitlab", fake_detector)
    with database.session() as db:
        row = views.find_provider(db, "gitlab")
        row.enabled, row.config, row.last_sync_at = True, config, clock.now()
        return row.id


def update(database, provider_id, ref, author, *, kind="review_requested", bot=True, state="open"):
    now = clock.now()
    with database.session() as db:
        db.add(
            AttentionItem(
                provider_id=provider_id,
                source="gitlab",
                kind=kind,
                fingerprint=f"{provider_id}:{kind}:{ref}",
                title=ref,
                state=state,
                payload={"ref": ref, "author": author, "bot": bot},
                first_seen_at=now,
                updated_at=now,
            )
        )


@pytest.fixture
def steps(monkeypatch):
    """What the faked GitLab answers per ref (a Step, None, or an error to raise); the calls made."""
    plan: dict[str, object] = {}
    calls: list[tuple[str, bool]] = []

    def advance(host, ref, *, may_merge):
        calls.append((ref, may_merge))
        answer = plan.get(ref, Step.MERGED if may_merge else None)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(bots.autopilot, "advance", advance)
    return plan, calls


def test_acts_only_for_trusted_bots_and_merges_once_per_project(database, steps):
    plan, calls = steps
    provider_id = gitlab(database, config={"auto_merge_bots": True, "host": "gl.example"})
    update(database, provider_id, "g/app!1", "group_12_bot_abc")
    update(database, provider_id, "g/app!2", "renovate")
    update(database, provider_id, "g/lib!3", "renovate", kind="merge_conflict")  # not one waiting for review
    update(database, provider_id, "g/lib!4", "renovate-fan")  # looks like a bot: not trusted
    update(database, provider_id, "g/lib!5", "group_3_bot_x", bot=False)
    update(database, provider_id, "g/web!6", "group_12_bot_abc", state="done")
    update(database, provider_id, "g/web!x", "group_12_bot_abc")  # a ref without a number: sorted first
    update(database, provider_id, "g/web!7", "group_12_bot_abc")
    update(database, provider_id, "g/web!8", "group_12_bot_abc")
    plan["g/web!7"] = ProviderError("glab: 405 not mergeable")
    plan["g/web!x"] = None  # nothing to do on it yet
    plan["g/app!2"] = Step.REBASED
    assert bots.run_bot_autopilot(database) == [
        ("g/app!1", Step.MERGED),
        ("g/app!2", Step.REBASED),
        ("g/web!8", Step.MERGED),
    ]
    # Oldest first per project. g/app!2 comes after a merge in its project: only a rebase may happen.
    # g/web!x has nothing to do and g/web!7 fails (left as it is): g/web!8 may still merge.
    assert calls == [("g/app!1", True), ("g/app!2", False), ("g/web!x", True), ("g/web!7", True), ("g/web!8", True)]


@pytest.mark.parametrize("config", [{}, {"auto_merge_bots": False}, {"auto_merge_bots": "yes"}])
def test_does_nothing_unless_turned_on(database, steps, config):
    provider_id = gitlab(database, config=config)
    update(database, provider_id, "g/app!1", "group_12_bot_abc")
    assert bots.run_bot_autopilot(database) == []
    assert steps[1] == []


def test_does_nothing_without_gitlab_or_with_it_off(database, steps):
    assert bots.run_bot_autopilot(database) == []
    provider_id = gitlab(database, config={"auto_merge_bots": True})
    update(database, provider_id, "g/app!1", "group_12_bot_abc")
    with database.session() as db:
        views.find_provider(db, "gitlab").enabled = False
    assert bots.run_bot_autopilot(database) == []
    assert steps[1] == []


def test_a_round_after_each_gitlab_sync_only(database, steps):
    pilot = bots.BotAutopilot(database)
    assert pilot.step() == []  # no GitLab yet
    provider_id = gitlab(database, config={"auto_merge_bots": True})
    update(database, provider_id, "g/app!1", "group_12_bot_abc")
    assert pilot.step() == [("g/app!1", Step.MERGED)]
    assert pilot.step() == []  # nothing synced since
    with database.session() as db:
        row = views.find_provider(db, "gitlab")
        row.last_sync_at += timedelta(minutes=5)
    assert pilot.step() == [("g/app!1", Step.MERGED)]


def test_the_switch_is_a_gitlab_setting(client):
    """Settings turns it on through the API like any other setting: GitLab takes it, GitHub does not."""
    client.post("/api/providers/gitlab/check")
    on = client.patch("/api/providers/gitlab", json={"config": {"auto_merge_bots": True}})
    assert (on.status_code, on.json()["config"]["auto_merge_bots"]) == (200, True)
    assert client.patch("/api/providers/github", json={"config": {"auto_merge_bots": True}}).status_code == 409
