"""GitHub through gh api: what needs you, PR health, bots, mentions."""

from charles.integrations import runner as cli
from charles.integrations.github import client as github
from charles.integrations.github.client import GitHub


def pr(number, **kw):
    return {
        "number": number,
        "title": f"PR {number}",
        "url": f"https://github.com/o/app/pull/{number}",
        "isDraft": False,
        "updatedAt": "2026-11-17T10:00:00Z",
        "createdAt": "2026-11-16T10:00:00Z",
        "repository": {"nameWithOwner": "o/app"},
        "author": {"login": "ana"},
        "headRefName": "feat",
        "baseRefName": "main",
        "headRefOid": f"sha{number}",
        "changedFiles": 3,
        "mergeable": "MERGEABLE",
        "mergeStateStatus": "BLOCKED",
        "reviewDecision": "REVIEW_REQUIRED",
        **kw,
    }


def checks(state):
    return {"nodes": [{"commit": {"statusCheckRollup": {"state": state} if state else None}}]}


SEARCHES = {
    "is:pr review-requested:@me draft:false": [
        pr(
            1,
            commits=checks("SUCCESS"),
            reviewThreads={"nodes": [{"isResolved": False}, {"isResolved": True}]},
            latestReviews={"nodes": [{"state": "APPROVED", "author": {"login": "sam"}}, {"state": "COMMENTED"}]},
            labels={"nodes": [{"name": "backend"}, {}]},
        ),
        pr(2, author={"login": "renovate[bot]"}, headRefName="renovate/x", mergeStateStatus="CLEAN"),
        {},  # a search hit GitHub could not type: dropped by the fragments, never a crash
    ],
    "is:pr author:@me": [
        pr(3, commits=checks("FAILURE"), reviewDecision="CHANGES_REQUESTED", author={"login": "me"}),
        pr(4, commits=checks("SUCCESS"), mergeStateStatus="CLEAN", reviewDecision="APPROVED"),
        pr(5, mergeable="CONFLICTING", mergeStateStatus="DIRTY"),
        pr(6, mergeStateStatus="BEHIND", commits=checks(None)),
        pr(7, mergeStateStatus="CLEAN", isDraft=True),
        pr(8, mergeStateStatus="UNSTABLE", commits=checks("FAILURE")),  # red, though GitHub would merge it
    ],
    "is:issue assignee:@me": [
        {
            "number": 9,
            "title": "Bug",
            "url": "https://github.com/o/app/issues/9",
            "repository": {"nameWithOwner": "o/app"},
        }
    ],
}
NOTIFICATIONS = [
    {
        "id": "71",
        "reason": "mention",
        "updated_at": "2026-11-17T09:00:00Z",
        "repository": {"full_name": "o/app"},
        "subject": {"type": "PullRequest", "title": "Add X", "url": "https://api.github.com/repos/o/app/pulls/12"},
    },
    {"id": "72", "reason": "team_mention", "subject": {"type": "Issue", "url": "nowhere"}},
    {"id": "73", "reason": "review_requested", "subject": {"type": "PullRequest"}},  # not a mention
    {"id": "74", "reason": "mention", "subject": {"type": "Commit"}},  # not a PR or issue
]


def fake_api(seen):
    def fake(argv, **_k):
        seen.append(argv)
        assert argv[:4] == ["gh", "api", "--hostname", "ghe.example"]
        if argv[4] == "graphql":
            query = argv[8].removeprefix("q=").removesuffix(" is:open archived:false")
            return {"data": {"search": {"nodes": SEARCHES[query]}}}
        return {"user": {"login": "me"}, "notifications?participating=true&per_page=50": NOTIFICATIONS}[argv[4]]

    return fake


def test_fetch(monkeypatch):
    seen = []
    monkeypatch.setattr(cli, "run_json", fake_api(seen))
    gh = GitHub({"host": "ghe.example", "bot_authors": "renovate, depbot"})
    assert gh.whoami() == "me"
    found = {(f.kind, f.ref): f for f in gh.fetch()}
    assert set(found) == {
        ("review_requested", "o/app#1"),
        ("review_requested", "o/app#2"),
        ("checks_failed", "o/app#3"),
        ("changes_requested", "o/app#3"),
        ("ready_to_merge", "o/app#4"),
        ("merge_conflict", "o/app#5"),
        ("merge_conflict", "o/app#6"),
        ("checks_failed", "o/app#8"),
        ("issue_assigned", "o/app#9"),
        ("github_mention", "notification:71"),
        ("github_mention", "notification:72"),
    }
    assert found["checks_failed", "o/app#3"].payload["author"] == "me"  # your own: your login under the title
    review = found["review_requested", "o/app#1"]
    assert review.project == "o/app"
    assert review.payload == {
        "author": "ana",
        "updated_at": "2026-11-17T10:00:00Z",
        "bot": False,
        "ci": "success",
        "threads": 1,
        "threads_total": 2,
        "head_sha": "sha1",
        "pipeline_url": "https://github.com/o/app/pull/1/checks",
        "files": 3,
        "merge_status": "blocked",
        "behind": None,
        "conflicts": False,
        "source_branch": "feat",
        "target_branch": "main",
        "labels": ["backend"],
        "created_at": "2026-11-16T10:00:00Z",
        "approved": False,
        "approved_by": ["sam"],
        "approvals_required": None,
        "approvals_left": None,
        "review_decision": "REVIEW_REQUIRED",
    }
    assert found["review_requested", "o/app#2"].payload["bot"] is True
    assert found["merge_conflict", "o/app#5"].payload["conflicts"] is True
    six = found["merge_conflict", "o/app#6"].payload
    assert (six["merge_status"], six["ci"], six["pipeline_url"]) == ("need_rebase", None, None)
    mention = found["github_mention", "notification:71"]
    assert (mention.url, mention.payload["page"], mention.payload["why"]) == (
        "https://ghe.example/o/app/pull/12",
        "#12 Add X",
        "mentioned",
    )
    other = found["github_mention", "notification:72"]
    assert (other.url, other.title, other.project, other.payload["page"]) == (None, "Mention", None, None)
    assert found["issue_assigned", "o/app#9"].payload["labels"] == []


def test_bots():
    gh = GitHub({})
    assert gh.host == "github.com"
    assert gh.is_bot({"author": {"login": "dependabot[bot]"}})
    assert gh.is_bot({"author": {"login": "some-app[bot]"}})  # any GitHub App
    assert gh.is_bot({"author": None, "headRefName": "renovate/lodash"})
    assert not gh.is_bot({"author": {"login": "ana"}, "headRefName": "feat"})
    assert GitHub({"bot_authors": ["ci-robot"]}).is_bot({"author": {"login": "CI-Robot"}})
    assert not GitHub({"bot_authors": ["ci-robot"]}).is_bot({"author": {"login": "renovate"}})


def test_search_tolerates_an_empty_answer(monkeypatch):
    monkeypatch.setattr(cli, "run_json", lambda *_a, **_k: None)
    assert GitHub({}).search("is:pr") == []


def test_logged_in_hosts(monkeypatch):
    out = (
        "github.com\n  ✓ Logged in to github.com account octo (keyring)\n"
        "ghe.example\n  ✓ Logged in to ghe.example as ana (oauth_token)\n"
        "old.example\n  X Failed to log in to old.example\n"
    )
    monkeypatch.setattr(cli, "run_all", lambda argv, **_k: out if argv == ["gh", "auth", "status"] else "")
    assert github.logged_in_hosts() == {"github.com": "octo", "ghe.example": "ana"}


def test_html_url():
    assert (
        github.html_url("https://api.github.com/repos/o/r/issues/4", "github.com") == "https://github.com/o/r/issues/4"
    )
    assert github.html_url("https://ghe/api/v3/repos/o/r/pulls/5", "ghe") == "https://ghe/o/r/pull/5"
    assert github.html_url("https://api.github.com/repos/o/r/commits/abc", "github.com") is None
