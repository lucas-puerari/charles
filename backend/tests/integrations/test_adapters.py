"""The adapters Charles ships: actions, how items read, thread URLs, logins."""

import pytest

from charles.core.exceptions import DomainValidationError
from charles.integrations import registry
from charles.integrations.adapter import Adapter
from charles.integrations.adapter import ItemRef
from charles.integrations.adapter import Presentation
from charles.integrations.base import ProviderError
from charles.integrations.code_review import bot_names
from charles.integrations.code_review import code_review_actions
from charles.integrations.github import actions as gh_actions
from charles.integrations.github import client as gh_client
from charles.integrations.github.adapter import GitHubAdapter
from charles.integrations.github.adapter import parse_thread as github_thread
from charles.integrations.gitlab import actions as gl_actions
from charles.integrations.gitlab.adapter import GitLabAdapter
from charles.integrations.gitlab.adapter import parse_thread as gitlab_thread
from charles.integrations.notion import actions as notion_actions
from charles.integrations.notion import client as notion_client
from charles.integrations.notion.adapter import NotionDocsAdapter
from charles.integrations.notion.adapter import NotionTasksAdapter

GITLAB_URL = "https://gitlab.example/g/app/-/merge_requests/7#note_1"


def test_gitlab_threads():
    thread = gitlab_thread(GITLAB_URL)
    assert (thread.source, thread.project, thread.ref, thread.url) == ("gitlab", "g/app", "g/app!7", GITLAB_URL)
    assert thread.key == "gitlab:gitlab.example/g/app!7#1"
    # The same thread from the diff tab, with a query, or another host case: one key.
    for same in (
        "https://gitlab.example/g/app/-/merge_requests/7/diffs#note_1",
        "https://GITLAB.example/g/App/-/merge_requests/7?tab=x#note_1",
    ):
        assert gitlab_thread(same).key == thread.key
    assert gitlab_thread("https://h/a/b/c/-/merge_requests/12").ref == "a/b/c!12"
    for bad in ("https://h/g/app/-/issues/3", "not a url", "https://h/-/merge_requests/1"):
        assert gitlab_thread(bad) is None


def test_github_threads():
    url = "https://github.com/o/App/pull/12#discussion_r99"
    thread = github_thread(url)
    assert (thread.source, thread.project, thread.ref, thread.url) == ("github", "o/App", "o/App#12", url)
    assert thread.key == "github:github.com/o/app#12#discussion_r99"
    assert github_thread("https://GitHub.com/o/App/pull/12/files?x=1#discussion_r99").key == thread.key
    assert github_thread("https://ghe.example/o/r/pull/3").url == "https://ghe.example/o/r/pull/3"
    for bad in ("https://github.com/o/r/issues/3", "https://github.com/o/pull/3", GITLAB_URL):
        assert github_thread(bad) is None
    assert registry.parse_thread(f"  {url} ").source == "github"
    assert registry.parse_thread(GITLAB_URL).source == "gitlab"
    assert registry.parse_thread("https://example.com/x") is None


def test_an_answer_may_ask_for_a_change_in_another_repository():
    # The review rules propose changes in another repository: the answer run must be allowed to make them there.
    for adapter, noun, short in ((GitLabAdapter, "merge request", "MR"), (GitHubAdapter, "pull request", "PR")):
        wording = adapter.thread_wording
        assert wording is not None
        assert wording.noun == noun
        assert f"put the worktree on the {short} head" in wording.work
        assert f"open its own {noun}" in wording.work
        assert f"or a separate {noun} in this one" in wording.work  # same repository too (a library first)
        assert f"push nothing to this {noun}" in wording.work
        assert "reply in the thread with what was decided" in wording.work  # the next run reads the thread


def test_code_review_actions_follow_the_state():
    green_bot = {"bot": True, "ci": "success", "merge_status": "not_approved", "conflicts": False}
    assert code_review_actions("review_requested", green_bot, can_retry=True) == ["approve", "merge"]
    assert code_review_actions("review_requested", {**green_bot, "conflicts": True}, can_retry=True) == ["approve"]
    assert code_review_actions("review_requested", {**green_bot, "ci": "running"}, can_retry=True) == ["approve"]
    stale_bot = {"bot": True, "ci": "failed", "merge_status": "need_rebase"}
    assert code_review_actions("review_requested", stale_bot, can_retry=True) == ["approve", "rebase", "retry_pipeline"]
    # someone else's request: you review it, you do not rebase it or re-run its CI
    assert code_review_actions("review_requested", {**stale_bot, "bot": False}, can_retry=True) == ["approve"]
    assert code_review_actions("checks_failed", {"ci": "failed"}, can_retry=True) == ["retry_pipeline"]
    assert code_review_actions("checks_failed", {"ci": "failed"}, can_retry=False) == []  # nothing to retry
    assert code_review_actions("merge_conflict", {"merge_status": "need_rebase"}, can_retry=False) == ["rebase"]
    conflict = {"merge_status": "conflict", "conflicts": True}
    assert code_review_actions("merge_conflict", conflict, can_retry=False) == []
    # GitLab's merge status lags after the target moves; the commit count does not
    unchecked_bot = {"bot": True, "ci": "success", "merge_status": "unchecked", "behind": 1, "conflicts": False}
    assert code_review_actions("review_requested", unchecked_bot, can_retry=True) == ["approve", "rebase"]
    assert code_review_actions("review_requested", {**unchecked_bot, "behind": 0}, can_retry=True) == ["approve"]
    assert code_review_actions("review_requested", {**unchecked_bot, "conflicts": True}, can_retry=True) == ["approve"]
    assert code_review_actions("review_requested", {**unchecked_bot, "bot": False}, can_retry=True) == ["approve"]
    # behind but mergeable (a merge-commit project): merge stays offered, rebase is there too
    behind_green = {**unchecked_bot, "merge_status": "mergeable"}
    assert code_review_actions("review_requested", behind_green, can_retry=True) == ["approve", "merge", "rebase"]
    # conflicts on a Renovate update: ask Renovate to recreate it, once, and only a bot's
    renovate = {"bot": True, "conflicts": True, "renovate_rebase": "unticked", "merge_status": "conflict"}
    assert code_review_actions("review_requested", renovate, can_retry=False) == ["approve", "recreate"]
    assert code_review_actions("review_requested", {**renovate, "renovate_rebase": "ticked"}, can_retry=False) == [
        "approve"
    ]
    assert code_review_actions("review_requested", {**renovate, "bot": False}, can_retry=False) == ["approve"]
    # already approved by you: no second approval, the rest still applies
    approved_bot = {**unchecked_bot, "you_approved": True, "ci": "failed"}
    assert code_review_actions("review_requested", approved_bot, can_retry=True) == ["rebase", "retry_pipeline"]
    assert GitLabAdapter().actions("checks_failed", {"ci": "failed", "pipeline_id": 9}) == ["retry_pipeline"]
    assert GitHubAdapter().actions("checks_failed", {"ci": "failed", "head_sha": "abc"}) == ["retry_pipeline"]


def test_presentation():
    gitlab, github = GitLabAdapter(), GitHubAdapter()
    assert gitlab.present("checks_failed", "g/app!3", {}) == Presentation("!3", "gitlab:g/app!3")
    assert gitlab.present("issue_assigned", "g/app#4", {}) == Presentation("#4", None)
    assert gitlab.present("gitlab_mention", "todo:31", {}) == Presentation(None, None)
    assert github.present("checks_failed", "o/r#3", {}) == Presentation("#3", "github:o/r#3")
    assert github.present("issue_assigned", "o/r#4", {}) == Presentation("#4", None)
    assert github.present("github_mention", "notification:7", {}) == Presentation(None, None)
    tasks = NotionTasksAdapter()
    assert tasks.present("notion_task", "page", {"task_id": "MRCV2-3"}) == Presentation("MRCV2-3", None)
    assert tasks.present("notion_comment", "d", {"task_id": "MRCV2-3"}) == Presentation()
    assert registry.present("gitlab", "checks_failed", None, {}) == Presentation()


def test_base_adapter_does_nothing_by_default():
    base = Adapter()
    with pytest.raises(NotImplementedError):
        base.client({})
    with pytest.raises(NotImplementedError):
        base.identify({})
    assert (base.unauthenticated({}), base.actions("k", {}), base.statuses({})) == ({}, [], [])
    assert (base.present("k", "r", {}), base.parse_thread("u")) == (Presentation(), None)
    with pytest.raises(DomainValidationError, match="'poke' is not available"):
        base.perform(ItemRef("k", "r", {}), "poke", {}, status=None, text=None)


def test_bot_names():
    assert bot_names({}, ("renovate",)) == ["renovate"]
    assert bot_names({"bot_authors": " Renovate , ,ci "}, ()) == ["renovate", "ci"]
    assert bot_names({"bot_authors": ["A"]}, ()) == ["a"]


@pytest.mark.parametrize(
    ("adapter", "module", "host", "pipeline"),
    [
        (GitLabAdapter(), gl_actions, "gitlab.com", {"pipeline_id": 9}),
        (GitHubAdapter(), gh_actions, "github.com", {"head_sha": "abc"}),
    ],
)
def test_code_host_actions_go_to_the_cli(monkeypatch, adapter, module, host, pipeline):
    calls = []
    for name in ("approve", "merge", "rebase", "retry_pipeline"):
        monkeypatch.setattr(module, name, lambda *a, _n=name, **k: calls.append((_n, a, k)))
    for action in ("approve", "merge", "rebase", "retry_pipeline"):
        adapter.perform(ItemRef("review_requested", "x/y!1", pipeline), action, {}, status=None, text=None)
    assert [c[0] for c in calls] == ["approve", "merge", "rebase", "retry_pipeline"]
    assert calls[1][2] == {"approve_first": True}
    assert calls[0][1][0] == host
    with pytest.raises(DomainValidationError):
        adapter.perform(ItemRef("review_requested", "x/y!1", {}), "reply", {}, status=None, text="hi")


def test_github_login(monkeypatch):
    adapter = GitHubAdapter()
    monkeypatch.setattr(gh_client, "logged_in_hosts", lambda: {"ghe.example": "ana", "github.com": "octo"})
    assert adapter.identify({}) == {"hosts": ["ghe.example", "github.com"], "host": "github.com", "account": "octo"}
    assert adapter.identify({"host": "ghe.example"})["account"] == "ana"
    monkeypatch.setattr(gh_client, "logged_in_hosts", lambda: {"ghe.example": "ana"})
    assert adapter.identify({})["host"] == "ghe.example"
    monkeypatch.setattr(gh_client, "logged_in_hosts", dict)
    with pytest.raises(ProviderError, match="gh is not logged in to any host"):
        adapter.identify({})
    assert adapter.unauthenticated({}) == {"hosts": []}
    assert isinstance(adapter.client({"host": "h"}), gh_client.GitHub)


def test_notion_actions(monkeypatch):
    done = []
    monkeypatch.setattr(notion_actions, "set_status", lambda *a, **k: done.append(("status", a, k)))
    monkeypatch.setattr(notion_actions, "reply", lambda *a: done.append(("reply", a, {})))
    tasks, docs = NotionTasksAdapter(), NotionDocsAdapter()
    task, comment = ItemRef("notion_task", "page", {}), ItemRef("notion_comment", "disc", {})
    tasks.perform(task, "set_status", {"status_property": "Stage"}, status=" Done ", text=None)
    docs.perform(comment, "reply", {}, status=None, text=" ok " + "x" * 3000)
    assert done[0] == ("status", ("page", "Done"), {"prop": "Stage", "prop_type": "status"})
    assert done[1][1][1].startswith("ok")
    assert len(done[1][1][1]) == 2000
    tasks.perform(comment, "reply", {}, status=None, text="thanks")  # the task provider replies to comments too
    assert done[2] == ("reply", ("disc", "thanks"), {})
    with pytest.raises(DomainValidationError, match="Choose the new status"):
        tasks.perform(task, "set_status", {}, status=" ", text=None)
    with pytest.raises(DomainValidationError, match="Write the reply first"):
        tasks.perform(comment, "reply", {}, status=None, text="")
    with pytest.raises(DomainValidationError, match="not available"):
        docs.perform(comment, "set_status", {}, status="x", text=None)


def test_notion_statuses(monkeypatch):
    schema = [{"name": "Status", "options": ["Todo", "Done"]}, {"name": "Stage", "options": ["A"]}]
    monkeypatch.setattr(notion_client, "source_schema", lambda source_id: schema if source_id == "db" else [])
    tasks = NotionTasksAdapter()
    assert tasks.statuses({}) == []
    assert tasks.statuses({"source_id": "db"}) == ["Todo", "Done"]
    assert tasks.statuses({"source_id": "db", "status_property": "Stage"}) == ["A"]
    assert tasks.statuses({"source_id": "other"}) == []
    assert NotionDocsAdapter().statuses({"source_id": "db"}) == []
