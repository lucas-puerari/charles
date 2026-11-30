"""GitLab through glab: what needs you, MR health, approvals, bots."""

import pytest

from charles.integrations import runner as cli
from charles.integrations.base import ProviderError
from charles.integrations.gitlab import client as gitlab
from charles.integrations.gitlab.client import GitLab


def mr(iid, **kw):
    return {
        "iid": iid,
        "project_id": 7,
        "title": f"MR {iid}",
        "web_url": f"https://gl/x/-/merge_requests/{iid}",
        "references": {"full": f"grp/app!{iid}"},
        "draft": False,
        "updated_at": "2026-11-17T10:00:00Z",
        "author": {"username": "ana"},
        **kw,
    }


class TestGitLab:
    def test_fetch(self, monkeypatch):
        resolved = {"notes": [{"resolvable": True, "resolved": True}]}
        unresolved = {"notes": [{"resolvable": True, "resolved": False}]}
        chatter = {"notes": [{"resolvable": False}]}
        responses = {
            "user": {"username": "me"},
            "merge_requests?scope=all&state=opened&reviewer_username=me&per_page=100": [
                mr(1, labels=["backend"], source_branch="feat", target_branch="main"),
                mr(2, draft=True),
                mr(8),
                mr(10, author={"username": "renovate-bot"}),  # approved by you, still yours to rebase or merge
            ],
            "projects/7/merge_requests/1/approvals": {
                "user_has_approved": False,
                "approvals_required": 2,
                "approvals_left": 1,
                "approved": False,
                "approved_by": [{"user": {"username": "sam"}}],
            },
            "projects/7/merge_requests/8/approvals": {"user_has_approved": True},
            "projects/7/merge_requests/10/approvals": {"user_has_approved": True},
            "projects/7/merge_requests/10?include_diverged_commits_count=true": {
                "diverged_commits_count": 29,
                "head_pipeline": {"status": "failed", "id": 50},
                "detailed_merge_status": "need_rebase",
            },
            "projects/7/merge_requests/10/discussions?per_page=100": [],
            "projects/7/merge_requests/3/approvals": {
                "approvals_required": 1,
                "approvals_left": 0,
                "approved": True,
                "approved_by": [{"user": {"username": "ana"}}],
            },
            "projects/7/merge_requests/4/approvals": {},
            "projects/7/merge_requests/5/approvals": {},
            "projects/7/merge_requests/6/approvals": {},
            "merge_requests?scope=created_by_me&state=opened&per_page=100": [
                mr(
                    3,
                    detailed_merge_status="ci_must_pass",
                    blocking_discussions_resolved=False,
                    author={"username": "me", "name": "Me Myself"},
                ),
                mr(4, detailed_merge_status="mergeable", blocking_discussions_resolved=True, author={"username": "me"}),
                # Mergeable with open threads: the project does not block on them, they still need you.
                mr(7, detailed_merge_status="mergeable", blocking_discussions_resolved=True, author={"username": "me"}),
                mr(5, detailed_merge_status="conflict", has_conflicts=True),
                mr(6, detailed_merge_status="need_rebase"),
            ],
            "projects/7/merge_requests/1?include_diverged_commits_count=true": {
                "diverged_commits_count": 7,
                "head_pipeline": {"status": "success", "id": 41, "web_url": "https://gl/p/41"},
                "changes_count": "1000+",
                "detailed_merge_status": "not_approved",
            },
            "projects/7/merge_requests/1/discussions?per_page=100": [resolved, unresolved, chatter],
            "projects/7/merge_requests/3?include_diverged_commits_count=true": {"head_pipeline": {"status": "failed"}},
            "projects/7/merge_requests/3/discussions?per_page=100": [unresolved, unresolved],
            "projects/7/merge_requests/4?include_diverged_commits_count=true": {
                "head_pipeline": {"status": "success"},
                "diverged_commits_count": 0,
            },
            "projects/7/merge_requests/4/discussions?per_page=100": [],
            "projects/7/merge_requests/5?include_diverged_commits_count=true": {
                "head_pipeline": {"status": "pending"},
                "diverged_commits_count": "3",
            },
            "projects/7/merge_requests/5/discussions?per_page=100": [{}],
            "projects/7/merge_requests/7/approvals": {},
            "projects/7/merge_requests/7?include_diverged_commits_count=true": {"head_pipeline": {"status": "success"}},
            "projects/7/merge_requests/7/discussions?per_page=100": [resolved, unresolved],
            "projects/7/merge_requests/6?include_diverged_commits_count=true": {
                "head_pipeline": None,
                "diverged_commits_count": True,
            },
            "projects/7/merge_requests/6/discussions?per_page=100": [],
            "todos?state=pending&per_page=100": [
                {
                    "id": 31,
                    "action_name": "directly_addressed",
                    "target_type": "MergeRequest",
                    "target": {"iid": 9, "title": "Add X", "state": "opened"},
                    "target_url": "https://gl/x/-/merge_requests/9#note_1",
                    "project": {"path_with_namespace": "grp/app"},
                    "author": {"username": "ana"},
                    "body": "@me   can you\ncheck this?",
                    "created_at": "2026-11-17T09:00:00Z",
                },
                {"id": 32, "action_name": "mentioned", "target_type": "Issue", "target": {"iid": 2, "state": "opened"}},
                {"id": 33, "action_name": "mentioned", "target": {"state": "merged"}},  # nobody waits any more
                {"id": 34, "action_name": "review_requested", "target": {"state": "opened"}},  # not a mention
            ],
            "issues?scope=assigned_to_me&state=opened&per_page=100": [
                {"title": "Bug", "web_url": "https://gl/i/1", "references": {"full": "grp/app#1"}}
            ],
        }
        seen = []

        def fake(argv, **_k):
            seen.append(argv)
            return responses[argv[4]]

        monkeypatch.setattr(cli, "run_json", fake)
        found = GitLab({"host": "gl.example"}).fetch()
        assert {(f.kind, f.ref) for f in found} == {
            ("review_requested", "grp/app!1"),
            ("review_requested", "grp/app!10"),
            ("checks_failed", "grp/app!3"),
            ("changes_requested", "grp/app!3"),
            ("ready_to_merge", "grp/app!4"),
            ("changes_requested", "grp/app!7"),
            ("ready_to_merge", "grp/app!7"),
            ("merge_conflict", "grp/app!5"),
            ("merge_conflict", "grp/app!6"),
            ("issue_assigned", "grp/app#1"),
            ("gitlab_mention", "todo:31"),
            ("gitlab_mention", "todo:32"),
        }
        assert {f.project for f in found} == {"grp/app", None}
        mention = next(f for f in found if f.ref == "todo:31")
        assert (mention.title, mention.url) == ("@me can you check this?", "https://gl/x/-/merge_requests/9#note_1")
        assert mention.payload == {
            "author": "ana",
            "updated_at": "2026-11-17T09:00:00Z",
            "page": "!9 Add X",
            "why": "addressed",
        }
        bare = next(f for f in found if f.ref == "todo:32")
        assert (bare.title, bare.payload["page"]) == ("Mention", "#2")
        by_ref = {f.ref: f.payload for f in found}
        assert (by_ref["grp/app!1"]["ci"], by_ref["grp/app!1"]["threads"]) == ("success", 1)
        assert by_ref["grp/app!1"]["threads_total"] == 2  # resolved + unresolved, not the chatter
        assert (by_ref["grp/app!1"]["you_approved"], by_ref["grp/app!1"]["bot"]) == (False, False)
        assert (by_ref["grp/app!10"]["you_approved"], by_ref["grp/app!10"]["bot"]) == (True, True)
        assert (by_ref["grp/app!3"]["ci"], by_ref["grp/app!3"]["threads"]) == ("failed", 2)
        assert by_ref["grp/app!5"]["ci"] == "running"
        first = by_ref["grp/app!1"]
        assert (first["approvals_left"], first["pipeline_id"], first["pipeline_url"]) == (1, 41, "https://gl/p/41")
        assert (first["approvals_required"], first["approved"], first["approved_by"]) == (2, False, ["sam"])
        # Your own MRs carry your account's name, the username when the host gives no name.
        assert next(f.payload for f in found if f.ref == "grp/app!3")["author"] == "Me Myself"
        assert next(f.payload for f in found if f.ref == "grp/app!4")["author"] == "me"
        for kind in ("checks_failed", "changes_requested"):
            own = next(f.payload for f in found if f.ref == "grp/app!3" and f.kind == kind)
            assert (own["approvals_required"], own["approvals_left"], own["approved"], own["approved_by"]) == (
                1,
                0,
                True,
                ["ana"],
            )
        assert [by_ref[f"grp/app!{i}"]["behind"] for i in (1, 3, 4, 5, 6)] == [7, None, 0, None, None]
        assert by_ref["grp/app!4"]["approvals_left"] is None
        assert by_ref["grp/app!4"]["approved_by"] == []
        assert sorted(call[4] for call in seen if "include_diverged_commits_count" in call[4]) == sorted(
            f"projects/7/merge_requests/{i}?include_diverged_commits_count=true" for i in (1, 3, 4, 5, 6, 7, 10)
        )
        assert sorted(call[4] for call in seen if call[4].endswith("/approvals")) == sorted(
            f"projects/7/merge_requests/{i}/approvals" for i in (1, 3, 4, 5, 6, 7, 8, 10)
        )
        assert (first["files"], first["merge_status"], first["conflicts"]) == (1000, "need_rebase", False)  # 7 behind
        assert first["renovate_rebase"] is None  # not a Renovate update
        assert by_ref["grp/app!3"]["files"] is None
        assert (by_ref["grp/app!5"]["merge_status"], by_ref["grp/app!5"]["conflicts"]) == ("conflict", True)
        assert gitlab.ci_status(None) is None
        assert gitlab.ci_status("weird") is None
        assert seen[0][:4] == ["glab", "api", "--hostname", "gl.example"]
        assert GitLab({}).host == "gitlab.com"

    def test_approval_fields_malformed(self):
        empty = {
            "approvals_required": None,
            "approvals_left": None,
            "approved": None,
            "approved_by": [],
            "approver_names": {},
        }
        assert gitlab.approval_fields(None) == empty
        assert gitlab.approval_fields({}) == empty
        assert (
            gitlab.approval_fields(
                {"approvals_required": True, "approvals_left": "1", "approved": 1, "approved_by": {}}
            )
            == empty
        )
        assert gitlab.approval_fields(
            {
                "approvals_required": 0,
                "approvals_left": 0,
                "approved": False,
                "approved_by": [
                    None,
                    {},
                    {"user": None},
                    {"user": {}},
                    {"user": {"username": 2}},
                    {"user": {"username": "sam", "name": "Sam Rossi"}},
                    {"user": {"username": "ann", "name": "  "}},  # a blank name: the username stays
                ],
            }
        ) == {
            "approvals_required": 0,
            "approvals_left": 0,
            "approved": False,
            "approved_by": ["sam", "ann"],
            "approver_names": {"sam": "Sam Rossi"},
        }

    @pytest.mark.parametrize("failed", ["review", "own"])
    def test_approvals_error_keeps_mr(self, monkeypatch, failed):
        responses = {
            "user": {"username": "me"},
            "merge_requests?scope=all&state=opened&reviewer_username=me&per_page=100": [mr(1)]
            if failed == "review"
            else [],
            "merge_requests?scope=created_by_me&state=opened&per_page=100": [mr(2, detailed_merge_status="mergeable")]
            if failed == "own"
            else [],
            "todos?state=pending&per_page=100": [],
            "issues?scope=assigned_to_me&state=opened&per_page=100": [],
        }
        iid = 1 if failed == "review" else 2
        responses[f"projects/7/merge_requests/{iid}?include_diverged_commits_count=true"] = {}
        responses[f"projects/7/merge_requests/{iid}/discussions?per_page=100"] = []

        def fake(argv, **_k):
            if argv[4].endswith("/approvals"):
                raise ProviderError("GitLab 500", "PROVIDER_ERROR")
            return responses[argv[4]]

        monkeypatch.setattr(cli, "run_json", fake)
        found = GitLab({}).fetch()
        assert len(found) == 1
        assert found[0].kind == ("review_requested" if failed == "review" else "ready_to_merge")
        assert {
            k: found[0].payload[k] for k in ("approvals_required", "approvals_left", "approved", "approved_by")
        } == {
            "approvals_required": None,
            "approvals_left": None,
            "approved": None,
            "approved_by": [],
        }

    def test_logged_in_hosts(self, monkeypatch):
        out = "gitlab.com\n  x API call failed: 401\ngl.example\n  ✓ Logged in to gl.example as me (keyring)\n"
        monkeypatch.setattr(cli, "run_all", lambda _argv, **_k: out)
        assert gitlab.logged_in_hosts() == {"gl.example": "me"}


def test_bot_detection():
    assert gitlab.is_bot({"author": {"username": "renovate-bot"}})
    assert gitlab.is_bot({"author": {"username": "group_12_bot_a66615685c1a4d6f0d76182464be432d"}})
    assert gitlab.is_bot({"author": {"username": "project_7_bot"}})
    assert gitlab.is_bot({"author": {"username": "ana"}, "source_branch": "renovate/fastapi-0.x"})
    assert not gitlab.is_bot({"author": {"username": "ana"}, "source_branch": "feat/x"})
    assert not gitlab.is_bot({})


def test_an_mr_gitlab_is_still_rechecking_is_read_once_more(monkeypatch):
    """Right after the target moved GitLab answers ``unchecked``: read again, the MR keeps its place in the inbox."""
    detail = "projects/7/merge_requests/4?include_diverged_commits_count=true"
    answers = {
        "user": {"username": "me"},
        "merge_requests?scope=all&state=opened&reviewer_username=me&per_page=100": [],
        "merge_requests?scope=created_by_me&state=opened&per_page=100": [mr(4, detailed_merge_status="unchecked")],
        "projects/7/merge_requests/4/discussions?per_page=100": [],
        "projects/7/merge_requests/4/approvals": {},
        "todos?state=pending&per_page=100": [],
        "issues?scope=assigned_to_me&state=opened&per_page=100": [],
    }
    reads = iter([{"detailed_merge_status": "unchecked"}, {"detailed_merge_status": "mergeable"}])
    slept = []

    def fake(argv, **_k):
        return next(reads) if argv[4] == detail else answers[argv[4]]

    monkeypatch.setattr(cli, "run_json", fake)
    monkeypatch.setattr(gitlab, "_sleep", slept.append)
    found = GitLab({}).fetch()
    assert [(f.kind, f.ref) for f in found] == [("ready_to_merge", "grp/app!4")]
    assert slept == [gitlab.RECHECK_S]


@pytest.mark.parametrize(
    ("status", "behind", "expected"),
    [
        ("mergeable", 26, "need_rebase"),  # GitLab's old answer, whatever the project's merge method
        ("not_approved", 1, "need_rebase"),
        ("unchecked", 2, "need_rebase"),
        ("mergeable", 0, "mergeable"),
        ("conflict", 3, "conflict"),
        ("mergeable", None, "mergeable"),
        ("mergeable", "5", "mergeable"),
    ],
)
def test_an_mr_behind_its_target_needs_a_rebase(status, behind, expected):
    assert gitlab.effective_status(status, behind) == expected
