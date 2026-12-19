"""Dependency updates on their own, against a faked GitLab: what is rebased, merged, or left alone."""

import pytest

from charles.integrations import runner as cli
from charles.integrations.gitlab import autopilot
from charles.integrations.gitlab import client as gitlab
from charles.integrations.gitlab import renovate
from charles.integrations.gitlab.autopilot import Step

BASE = "projects/g%2Fapp/merge_requests/7"
GREEN = {
    "state": "opened",
    "draft": False,
    "has_conflicts": False,
    "rebase_in_progress": False,
    "sha": "abc",
    "detailed_merge_status": "mergeable",
    "head_pipeline": {"status": "success", "sha": "abc"},
}


@pytest.fixture
def gitlab_mr(monkeypatch):
    """Answers reads with ``state["mr"]`` and ``state["approvals"]``; records every write."""
    state = {"mr": dict(GREEN), "approvals": {"user_has_approved": True, "approvals_left": 0}, "writes": []}

    def run_json(argv, **_kw):
        return state["approvals"] if argv[-1].endswith("/approvals") else state["mr"]

    monkeypatch.setattr(cli, "run_json", run_json)
    monkeypatch.setattr(cli, "run", lambda argv, **_kw: state["writes"].append(argv[4:]))
    return state


def test_merges_a_green_update_naming_its_head(gitlab_mr):
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.MERGED
    assert gitlab_mr["writes"] == [
        ["-X", "PUT", f"{BASE}/merge", "-f", "sha=abc", "-F", "should_remove_source_branch=true"]
    ]


def test_approves_first_only_when_an_approval_is_missing_and_allowed(gitlab_mr):
    gitlab_mr["approvals"] = {"user_has_approved": False, "approvals_left": 1, "user_can_approve": True}
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.MERGED
    assert gitlab_mr["writes"][0] == ["-X", "POST", f"{BASE}/approve", "-f", "sha=abc"]
    gitlab_mr["writes"].clear()
    gitlab_mr["approvals"] = {"user_has_approved": False, "approvals_left": 1, "user_can_approve": False}
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is None
    assert gitlab_mr["writes"] == []


def test_rebases_one_behind_its_target(gitlab_mr):
    gitlab_mr["mr"] |= {"detailed_merge_status": "need_rebase"}
    assert autopilot.advance("gl", "g/app!7", may_merge=False) is Step.REBASED
    assert gitlab_mr["writes"] == [["-X", "PUT", f"{BASE}/rebase"]]


@pytest.mark.parametrize("status", ["unchecked", "checking", "commits_status"])
def test_rebases_one_behind_while_gitlab_still_rechecks_it(gitlab_mr, status):
    gitlab_mr["mr"] |= {"detailed_merge_status": status, "diverged_commits_count": 1}
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.REBASED
    assert gitlab_mr["writes"] == [["-X", "PUT", f"{BASE}/rebase"]]


def test_rebases_an_update_gitlab_still_calls_mergeable_when_behind(gitlab_mr):
    gitlab_mr["mr"] |= {"diverged_commits_count": 26}  # merged only once up to date, whatever the merge method
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.REBASED
    assert gitlab_mr["writes"] == [["-X", "PUT", f"{BASE}/rebase"]]


@pytest.mark.parametrize(
    "change",
    [
        {"state": "merged"},
        {"draft": True},
        {"has_conflicts": True},  # not Renovate's: no checkbox to tick
        {"has_conflicts": True, "description": "Update x.\n - [x] <!-- rebase-check -->If you want to rebase"},
        {"rebase_in_progress": True},
        {"head_pipeline": {"status": "running", "sha": "abc"}},
        {"head_pipeline": {"status": "failed", "sha": "old"}},  # failed, but not on the head
        {"head_pipeline": {"status": "success", "sha": "old"}},  # green, but not on the head
        {"head_pipeline": None},
        {"detailed_merge_status": "ci_must_pass"},
        {"detailed_merge_status": "unchecked", "diverged_commits_count": 0},
        {"detailed_merge_status": "unchecked", "diverged_commits_count": None},
    ],
)
def test_leaves_alone_what_is_not_safe(gitlab_mr, change):
    gitlab_mr["mr"] |= change
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is None
    assert gitlab_mr["writes"] == []


def test_reports_a_pipeline_failed_on_its_head_and_does_nothing(gitlab_mr):
    gitlab_mr["mr"] |= {"head_pipeline": {"status": "failed", "sha": "abc"}, "detailed_merge_status": "ci_must_pass"}
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.FAILING
    assert gitlab_mr["writes"] == []


def test_rebases_a_failed_update_behind_its_target_first(gitlab_mr):
    gitlab_mr["mr"] |= {"head_pipeline": {"status": "failed", "sha": "abc"}, "diverged_commits_count": 2}
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.REBASED


MAJOR = "| Package | Change |\n|---|---|\n| lib | `==1.4.2` → `==2.0.0` |\n\n - [ ] <!-- rebase-check -->retry"


@pytest.mark.parametrize("pipeline", ["success", "failed", "running"])
def test_closes_a_major_update_with_a_note(gitlab_mr, pipeline):
    gitlab_mr["mr"] |= {"description": MAJOR, "head_pipeline": {"status": pipeline, "sha": "abc"}}
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.CLOSED_MAJOR
    close, note = gitlab_mr["writes"]
    assert note[:3] == ["-X", "POST", f"{BASE}/notes"]
    assert "`lib ==1.4.2 → ==2.0.0` is a major update" in note[4]
    assert close == ["-X", "PUT", BASE, "-f", "state_event=close"]


def test_asks_renovate_to_recreate_a_conflicting_branch_once(gitlab_mr):
    body = "Bump x.\n\n - [ ] <!-- rebase-check -->If you want to rebase/retry this MR, check this box\n - [ ] other"
    gitlab_mr["mr"] |= {"has_conflicts": True, "description": body, "head_pipeline": {"status": "running"}}
    assert autopilot.advance("gl", "g/app!7", may_merge=True) is Step.RECREATE_ASKED
    ticked = body.replace("- [ ] <!-- rebase-check -->", "- [x] <!-- rebase-check -->")
    assert gitlab_mr["writes"] == [["-X", "PUT", BASE, "-f", f"description={ticked}"]]
    assert "- [ ] other" in ticked  # only that line


def test_one_merge_per_project_per_round(gitlab_mr):
    assert autopilot.advance("gl", "g/app!7", may_merge=False) is None
    assert gitlab_mr["writes"] == []


def test_only_trusted_bots():
    bots = ["renovate", "dependabot"]
    assert gitlab.is_trusted_bot("group_12_bot_4e63d913", bots)
    assert gitlab.is_trusted_bot("Renovate", bots)
    assert not gitlab.is_trusted_bot("renovate-fan", bots)  # contains a bot's name: anyone could
    assert not gitlab.is_trusted_bot("ann", bots)


@pytest.mark.parametrize(
    ("old", "new", "major"),
    [
        ("==0.17.2", "==0.18.0", False),  # 0.x: a minor, whatever semver says of it
        ("v2.9.1", "v3.0.0", True),
        (">=0.24,<0.25", ">=1.0,<2", True),
        (">=1.0,<2", ">=2,<3", True),
        ("^9", "^10.0.0", True),
        ("1.9", "10.0", True),
        ("18.4-alpine", "18.6-alpine", False),
        ("3.12", "3.13", False),
        ("abc1234", "def5678", False),  # a digest has no major
        ("sha256:0123abcd", "sha256:9876fedc", False),
        ("^1.2.3", "^1.3.0", False),
    ],
)
def test_a_major_is_the_first_number_going_up(old, new, major):
    description = f"| Package | Change |\n|---|---|\n| x | `{old}` → `{new}` |"
    assert (renovate.major_update(description) is not None) is major


@pytest.mark.parametrize(
    "row",
    [
        "| [vitest](https://vitest.dev) | [`5.0.5` → `6.0.0`](https://renovatebot.com/diffs/npm/vitest/5.0.5/6.0.0) |",
        "| kube-prometheus-stack | major | `87.1.0` -> `88.0.0` |",
        "| [img](https://x) ([source](https://y)) | image | major | `v1` → `v1.2` |",  # the Update column says so
    ],
)
def test_reads_every_table_renovate_writes(row):
    assert renovate.major_update(f"| Package | Update | Change |\n|---|---|---|\n{row}") is not None


def test_names_the_package_without_its_links():
    row = "| [cryptography](https://c) ([changelog](https://l)) | `==50.0.2` → `==51.0.1` |"
    assert renovate.major_update(row) == "cryptography ==50.0.2 → ==51.0.1"


def test_no_table_no_major():
    assert renovate.major_update(None) is None
    assert renovate.major_update("Bump things") is None
