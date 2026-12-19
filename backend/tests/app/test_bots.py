"""Dependency updates on autopilot over SQLite, with GitLab faked: who it acts for, how often, when it is off."""

from datetime import timedelta
from string import Template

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
from charles.modules.tasks import views as task_views
from tests.conftest import fake_detector
from tests.utils.settings import allow_folders
from tests.utils.settings import turn_off_cli


def gitlab(database, *, config):
    """GitLab set up and on, with ``config``; its id."""
    bus = bootstrap(database)
    bus.handle(RegisterCatalogProviders())
    sync.refresh_status(database, bus, "gitlab", fake_detector)
    with database.session() as db:
        row = views.find_provider(db, "gitlab")
        row.enabled, row.config, row.last_sync_at = True, config, clock.now()
        return row.id


def update(database, provider_id, ref, author, *, kind="review_requested", bot=True, state="open", sha="abc"):
    """An update waiting in the inbox; its item id."""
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
                url=f"https://gl.example/{ref.replace('!', '/-/merge_requests/')}",
                payload={"ref": ref, "author": author, "bot": bot, "head_sha": sha},
                first_seen_at=now,
                updated_at=now,
            )
        )
        db.flush()
        return db.query(AttentionItem).filter_by(fingerprint=f"{provider_id}:{kind}:{ref}").one().id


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


@pytest.fixture
def fixes(monkeypatch, steps, database, tmp_path):
    """Every update fails on its head; ``g/*`` projects have a clone; the prompt without its shared blocks."""
    plan, _ = steps
    allow_folders(database, [tmp_path])
    for ref in ("g/app!1", "g/app!2", "g/web!3", "h/none!4"):
        plan[ref] = Step.FAILING
    monkeypatch.setattr(
        bots, "main_clone", lambda _repos, project: f"{tmp_path}/{project}" if project[0] == "g" else None
    )
    monkeypatch.setattr(bots, "FIX_PROMPT", Template("Fix $url ($title) at $sha"))
    return plan


def fix_runs(database, item_id):
    with database.session() as db:
        return [
            (r.title, r.status, r.project_dir, r.prompt, r.prompt_id) for r in task_views.runs_for_item(db, item_id)
        ]


def test_a_failed_update_queues_one_run_per_head_one_per_project(database, fixes, tmp_path):
    provider_id = gitlab(database, config={"auto_merge_bots": True})
    first = update(database, provider_id, "g/app!1", "group_12_bot_abc", sha="a" * 40)
    second = update(database, provider_id, "g/app!2", "group_12_bot_abc")
    web = update(database, provider_id, "g/web!3", "renovate")
    unknown = update(database, provider_id, "h/none!4", "renovate")
    assert bots.run_bot_autopilot(database) == [("g/app!1", Step.FIX_QUEUED), ("g/web!3", Step.FIX_QUEUED)]
    url = "https://gl.example/g/app/-/merge_requests/1"
    assert fix_runs(database, first) == [
        (
            f"Fix or drop dependency update: g/app!1 @ {'a' * 12}",
            "queued",
            f"{tmp_path}/g/app",
            f"Fix {url} (g/app!1) at {'a' * 40}",
            None,
        )
    ]
    # g/app!2 waits for the run on its project; h/none has no clone in the workspace.
    assert fix_runs(database, second) == fix_runs(database, unknown) == []
    assert len(fix_runs(database, web)) == 1
    assert bots.run_bot_autopilot(database) == []  # still at work: nothing more


def test_a_new_head_gets_a_new_run_up_to_a_limit(database, fixes):
    provider_id = gitlab(database, config={"auto_merge_bots": True})
    item = update(database, provider_id, "g/web!3", "renovate", sha="s0")
    for n in range(bots.MAX_FIX_RUNS + 1):
        with database.session() as db:
            for run in task_views.runs_for_item(db, item):
                run.status = "done"
            db.get(AttentionItem, item).payload = {**db.get(AttentionItem, item).payload, "head_sha": f"s{n}"}
        queued = n < bots.MAX_FIX_RUNS
        assert bots.run_bot_autopilot(database) == ([("g/web!3", Step.FIX_QUEUED)] if queued else [])
        assert bots.run_bot_autopilot(database) == []  # same head: once
    assert len(fix_runs(database, item)) == bots.MAX_FIX_RUNS


def test_a_run_that_cannot_be_queued_is_skipped(database, fixes, monkeypatch):
    provider_id = gitlab(database, config={"auto_merge_bots": True})
    item = update(database, provider_id, "g/web!3", "renovate")
    allow_folders(database, [])  # no workspace: the run is refused when queued
    assert bots.run_bot_autopilot(database) == []
    turn_off_cli(database, bots.FIX_CLI)
    assert bots.run_bot_autopilot(database) == []
    assert fix_runs(database, item) == []
