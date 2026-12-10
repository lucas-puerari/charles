"""RunItemAction: the fast actions through glab and ntn (CLI calls recorded, never run)."""

from datetime import UTC
from datetime import datetime
import json

import pytest

from charles.core.exceptions import DomainValidationError
from charles.integrations import runner as cli
from charles.integrations.base import ProviderError
from charles.integrations.gitlab import actions as gitlab_actions
from charles.modules.inbox.domain.commands import RunItemAction
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.inbox.service.handlers.command_handlers import run_item_action
from tests.modules.inbox.fakes import InMemoryItems
from tests.utils.fakes import FakeUnitOfWork


def perform(item, action, config, body):
    """Run ``action`` on ``item`` through the handler, as the API does."""
    item.id = 1
    command = RunItemAction(item_id=1, action=action, config=config, status=body.get("status"), text=body.get("text"))
    run_item_action(command, FakeUnitOfWork(InMemoryItems(item)))


AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)


def make(**fields):
    """An item with the columns a test does not care about filled in."""
    return AttentionItem(**{"fingerprint": "f", "title": "t", "first_seen_at": AT, "updated_at": AT} | fields)


def item(source, kind, ref):
    return make(source=source, kind=kind, payload={"ref": ref})


def mr_item(kind, **payload):
    return make(source="gitlab", kind=kind, payload={"ref": "grp/app!3", **payload})


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def run(argv, **kw):
        seen.append((argv, kw.get("stdin")))
        return ""

    def run_json(argv, **kw):
        seen.append((argv, kw.get("stdin")))
        return {}

    monkeypatch.setattr(cli, "run", run)
    monkeypatch.setattr(cli, "run_json", run_json)
    return seen


def test_gitlab(calls):
    perform(item("gitlab", "review_requested", "grp/sub/app!12"), "approve", {"host": "gl.example"}, {})
    perform(item("gitlab", "ready_to_merge", "grp/sub/app!12"), "merge", {}, {})
    assert calls[0][0] == [
        "glab",
        "api",
        "--hostname",
        "gl.example",
        "projects/grp%2Fsub%2Fapp/merge_requests/12/approvals",
    ]
    assert calls[1][0] == [
        "glab",
        "api",
        "--hostname",
        "gl.example",
        "-X",
        "POST",
        "projects/grp%2Fsub%2Fapp/merge_requests/12/approve",
    ]
    assert calls[2][0][-1] == "projects/grp%2Fsub%2Fapp/merge_requests/12"  # merged already? checked first
    assert calls[3][0] == [
        "glab",
        "api",
        "--hostname",
        "gitlab.com",
        "-X",
        "PUT",
        "projects/grp%2Fsub%2Fapp/merge_requests/12/merge",
    ]


def test_gitlab_rebase_and_retry(calls):
    perform(mr_item("merge_conflict", merge_status="need_rebase"), "rebase", {}, {})
    perform(mr_item("checks_failed", ci="failed", pipeline_id=41), "retry_pipeline", {}, {})
    assert calls[0][0][-3:] == ["-X", "PUT", "projects/grp%2Fapp/merge_requests/3/rebase"]
    assert calls[1][0][-3:] == ["-X", "POST", "projects/grp%2Fapp/pipelines/41/retry"]


def fake_gitlab(monkeypatch, approvals, state="opened"):
    writes = []
    monkeypatch.setattr(
        cli, "run_json", lambda argv, **_k: approvals if argv[-1].endswith("/approvals") else {"state": state}
    )
    monkeypatch.setattr(cli, "run", lambda argv, **_k: writes.append(argv[-3:]))
    return writes


def test_bot_merge_approves_first(monkeypatch):
    bot = mr_item("review_requested", bot=True, ci="success", merge_status="not_approved")
    writes = fake_gitlab(monkeypatch, {"user_has_approved": False})
    perform(bot, "merge", {}, {})
    assert writes == [
        ["-X", "POST", "projects/grp%2Fapp/merge_requests/3/approve"],
        ["-X", "PUT", "projects/grp%2Fapp/merge_requests/3/merge"],
    ]
    # approval not needed or not allowed: merge anyway; GitLab says if it still needs one
    writes = fake_gitlab(monkeypatch, {"user_has_approved": False, "user_can_approve": False})
    perform(bot, "merge", {}, {})
    assert writes == [["-X", "PUT", "projects/grp%2Fapp/merge_requests/3/merge"]]


def test_merge_names_the_head_it_read(monkeypatch):
    writes = []
    monkeypatch.setattr(cli, "run_json", lambda argv, **_k: {"state": "opened", "sha": "abc123"})
    monkeypatch.setattr(cli, "run", lambda argv, **_k: writes.append(argv[-5:]))
    perform(mr_item("ready_to_merge"), "merge", {}, {})
    assert writes == [["-X", "PUT", "projects/grp%2Fapp/merge_requests/3/merge", "-f", "sha=abc123"]]


def test_merge_says_why_gitlab_will_not_merge(monkeypatch):
    writes = []
    mr = {"state": "opened", "sha": "abc123", "detailed_merge_status": "ci_still_running"}
    monkeypatch.setattr(cli, "run_json", lambda argv, **_k: mr)
    monkeypatch.setattr(cli, "run", lambda argv, **_k: writes.append(argv))
    with pytest.raises(DomainValidationError, match="grp/app!3 yet: its pipeline is still running"):
        perform(mr_item("ready_to_merge"), "merge", {}, {})
    assert writes == []  # nothing sent: GitLab would answer a bare 405


def test_merge_turns_a_bare_405_into_a_reason(monkeypatch):
    def refuse(argv, **_k):
        raise ProviderError("glab: 405 Method Not Allowed (HTTP 405)")

    mr = {"state": "opened", "detailed_merge_status": "merge_time"}
    monkeypatch.setattr(cli, "run_json", lambda argv, **_k: mr)
    monkeypatch.setattr(cli, "run", refuse)
    with pytest.raises(DomainValidationError, match=r"refused to merge grp/app!3 \(merge_time\)"):
        perform(mr_item("ready_to_merge"), "merge", {}, {})
    monkeypatch.setattr(cli, "run", lambda argv, **_k: (_ for _ in ()).throw(ProviderError("glab: 500")))
    with pytest.raises(ProviderError, match="500"):
        perform(mr_item("ready_to_merge"), "merge", {}, {})


def test_asks_renovate_to_recreate_once(monkeypatch):
    writes = []
    description = {"description": "Bump.\n - [ ] <!-- rebase-check -->Check this box"}
    monkeypatch.setattr(cli, "run_json", lambda argv, **_k: description)
    monkeypatch.setattr(cli, "run", lambda argv, **_k: writes.append(argv[-4:]))
    item = mr_item("review_requested", bot=True, conflicts=True, renovate_rebase="unticked")
    perform(item, "recreate", {}, {})
    assert writes == [
        [
            "PUT",
            "projects/grp%2Fapp/merge_requests/3",
            "-f",
            "description=Bump.\n - [x] <!-- rebase-check -->Check this box",
        ]
    ]
    description["description"] = "Bump.\n - [x] <!-- rebase-check -->Check this box"
    perform(item, "recreate", {}, {})
    assert len(writes) == 1  # already asked: nothing more
    description["description"] = "A human's MR"
    with pytest.raises(DomainValidationError, match="no Renovate rebase checkbox"):
        perform(item, "recreate", {}, {})


def test_merge_already_merged_is_quiet(monkeypatch):
    writes = fake_gitlab(monkeypatch, {"user_has_approved": True}, state="merged")
    perform(mr_item("ready_to_merge"), "merge", {}, {})
    assert writes == []  # the Reviewer got there first


@pytest.mark.parametrize(
    ("approvals", "error"),
    [
        ({"user_has_approved": True}, None),
        ({"user_has_approved": False, "user_can_approve": False}, "does not let you"),
    ],
)
def test_gitlab_approve_checks_first(monkeypatch, approvals, error):
    posted = []
    monkeypatch.setattr(cli, "run_json", lambda _argv, **_k: approvals)
    monkeypatch.setattr(cli, "run", lambda argv, **_k: posted.append(argv))
    review = item("gitlab", "review_requested", "grp/app!3")
    if error:
        with pytest.raises(DomainValidationError, match=error):
            perform(review, "approve", {}, {})
    else:
        perform(review, "approve", {}, {})  # already approved: nothing to do, no error
    assert posted == []


def test_notion(calls):
    task = item("notion_tasks", "notion_task", "page-1")
    perform(task, "set_status", {"status_property": "Stage", "status_type": "select"}, {"status": "Done"})
    assert calls[0][0][:5] == ["ntn", "api", "/v1/pages/page-1", "-X", "PATCH"]
    assert json.loads(calls[0][1]) == {"properties": {"Stage": {"select": {"name": "Done"}}}}
    perform(item("notion_docs", "notion_comment", "disc-1"), "reply", {}, {"text": " ok "})
    assert json.loads(calls[1][1]) == {"discussion_id": "disc-1", "rich_text": [{"text": {"content": "ok"}}]}
    perform(task, "set_status", {}, {"status": "Doing"})
    assert json.loads(calls[2][1]) == {"properties": {"Status": {"status": {"name": "Doing"}}}}


def test_validation(calls):
    with pytest.raises(DomainValidationError, match="not available"):
        perform(item("gitlab", "checks_failed", "g/p!1"), "merge", {}, {})
    with pytest.raises(DomainValidationError, match="Unexpected reference"):
        perform(item("gitlab", "review_requested", "nonsense"), "approve", {}, {})
    with pytest.raises(DomainValidationError, match="status"):
        perform(item("notion_tasks", "notion_task", "p"), "set_status", {}, {"status": " "})
    with pytest.raises(DomainValidationError, match="reply"):
        perform(item("notion_docs", "notion_comment", "d"), "reply", {}, {})
    assert calls == []


def test_approve_at_a_head_names_it(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "run_json", lambda argv, **_k: {"user_has_approved": False})
    monkeypatch.setattr(cli, "run", lambda argv, **_k: calls.append(argv[4:]))
    gitlab_actions.approve("gitlab.example", "grp/app!3", sha="abc123")
    assert calls == [["-X", "POST", "projects/grp%2Fapp/merge_requests/3/approve", "-f", "sha=abc123"]]
