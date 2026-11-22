"""Fast actions on a pull request through gh api: argv, idempotency, refusals."""

import pytest

from charles.core.exceptions import DomainValidationError
from charles.integrations import runner as cli
from charles.integrations.base import ProviderError
from charles.integrations.github import actions

GH = ["gh", "api", "--hostname", "github.com"]
PULL = "repos/o/app/pulls/7"


class Fake:
    """``gh api`` double: answers JSON reads from ``reads``, records writes, may refuse them."""

    def __init__(self, reads, refuse=False):
        self.reads, self.refuse, self.writes = reads, refuse, []

    def run_json(self, argv, **_k):
        assert argv[:4] == GH
        return self.reads[argv[4]]

    def run(self, argv, **_k):
        if self.refuse:
            raise ProviderError("Can not approve your own pull request")
        self.writes.append(argv[4:])
        return ""


def use(monkeypatch, reads, refuse=False):
    fake = Fake(reads, refuse)
    monkeypatch.setattr(cli, "run_json", fake.run_json)
    monkeypatch.setattr(cli, "run", fake.run)
    return fake


def reviews(*states):
    return [{"user": {"login": login}, "state": state} for login, state in states]


def test_bad_reference():
    with pytest.raises(DomainValidationError, match="Unexpected reference"):
        actions.approve("github.com", "app#7")
    with pytest.raises(DomainValidationError, match="Unexpected reference"):
        actions.rebase("github.com", "o/app!7")


def test_approve(monkeypatch):
    fake = use(monkeypatch, {"user": {"login": "me"}, f"{PULL}/reviews?per_page=100": reviews(("sam", "APPROVED"))})
    actions.approve("github.com", "o/app#7")
    assert fake.writes == [["-X", "POST", f"{PULL}/reviews", "-f", "event=APPROVE"]]


def test_approve_is_idempotent(monkeypatch):
    # Your latest review decides; comments do not change it.
    done = reviews(("me", "CHANGES_REQUESTED"), ("me", "APPROVED"), ("me", "COMMENTED"))
    fake = use(monkeypatch, {"user": {"login": "me"}, f"{PULL}/reviews?per_page=100": done})
    actions.approve("github.com", "o/app#7")
    assert fake.writes == []


def test_approve_refused(monkeypatch):
    use(monkeypatch, {"user": {"login": "me"}, f"{PULL}/reviews?per_page=100": None}, refuse=True)
    with pytest.raises(DomainValidationError, match="did not take the approval: Can not approve"):
        actions.approve("github.com", "o/app#7")


def test_merge(monkeypatch):
    fake = use(monkeypatch, {PULL: {"merged": False}})
    actions.merge("github.com", "o/app#7", approve_first=False)
    assert fake.writes == [["-X", "PUT", f"{PULL}/merge"]]


def test_merge_approves_first_when_it_may(monkeypatch):
    reads = {"user": {"login": "me"}, f"{PULL}/reviews?per_page=100": [], PULL: {"merged": True}}
    fake = use(monkeypatch, reads, refuse=True)  # the approval is refused: skipped, and it is already merged
    actions.merge("github.com", "o/app#7", approve_first=True)
    assert fake.writes == []


def test_rebase(monkeypatch):
    fake = use(monkeypatch, {})
    actions.rebase("github.com", "o/app#7")
    assert fake.writes == [["-X", "PUT", f"{PULL}/update-branch"]]


def test_retry_pipeline(monkeypatch):
    runs = "repos/o/app/actions/runs?head_sha=abc&status=failure"
    fake = use(monkeypatch, {runs: {"workflow_runs": [{"id": 1}, {"id": 2}]}})
    actions.retry_pipeline("github.com", "o/app#7", "abc")
    assert fake.writes == [
        ["-X", "POST", "repos/o/app/actions/runs/1/rerun-failed-jobs"],
        ["-X", "POST", "repos/o/app/actions/runs/2/rerun-failed-jobs"],
    ]
    use(monkeypatch, {runs: None})
    with pytest.raises(DomainValidationError, match="No failed GitHub Actions run"):
        actions.retry_pipeline("github.com", "o/app#7", "abc")
