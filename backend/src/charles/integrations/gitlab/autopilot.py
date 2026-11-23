"""Dependency updates on their own: rebase one behind its target, merge one whose pipeline passed.

What ``advance`` does is decided on the merge request as GitLab has it now, never on a synced copy. On conflicts it
only asks Renovate to recreate its branch (the rebase checkbox of its description); it never acts on a failed or
running pipeline, a draft, or a rebase in progress: those wait, in the inbox, for you.
"""

from enum import StrEnum

from charles.integrations import runner
from charles.integrations.gitlab import renovate
from charles.integrations.gitlab.actions import _target
from charles.integrations.gitlab.client import effective_status

_WAITING = {"created", "waiting_for_resource", "preparing", "pending", "running", "scheduled"}
_MERGEABLE = {"mergeable", "not_approved"}


class Step(StrEnum):
    """What ``advance`` did."""

    REBASED = "rebased"
    MERGED = "merged"
    RECREATE_ASKED = "asked Renovate to recreate"


def advance(host: str, ref: str, *, may_merge: bool) -> Step | None:
    """Rebase or merge the dependency update ``ref`` (``group/project!iid``) when it is safe; what it did, if any.

    ``may_merge``: ``False`` once the project had a merge this round (fast-forward projects: the other updates
    need a rebase first). The merge names the head it checked, so GitLab refuses it if the branch moved; it
    approves first only when GitLab lets the user approve and an approval is missing.
    """
    glab, encoded, base = _target(host, ref)
    mr = runner.run_json([*glab, f"{base}?include_rebase_in_progress=true&include_diverged_commits_count=true"])
    pipeline = mr.get("head_pipeline") or {}
    if mr.get("state") != "opened" or mr.get("draft") or mr.get("rebase_in_progress"):
        return None
    if mr.get("has_conflicts"):
        return _ask_renovate(glab, base, str(mr.get("description") or ""))
    if pipeline.get("status") in _WAITING:
        return None
    behind = mr.get("diverged_commits_count")
    project = runner.run_json([*glab, f"projects/{encoded}"])
    status = effective_status(mr.get("detailed_merge_status"), behind, project.get("merge_method"))
    # GitLab recomputes the merge status lazily after the target moves (``unchecked``, ``checking``,
    # ``commits_status`` for a while): commits missing from the target say it is behind before it does.
    if status == "need_rebase" or (status not in _MERGEABLE and type(behind) is int and behind > 0):
        runner.run([*glab, "-X", "PUT", f"{base}/rebase"])
        return Step.REBASED
    sha = mr.get("sha")
    green = pipeline.get("status") == "success" and pipeline.get("sha") == sha
    if not (may_merge and green and status in _MERGEABLE):
        return None
    approvals = runner.run_json([*glab, f"{base}/approvals"])
    if not approvals.get("user_has_approved") and approvals.get("approvals_left"):
        if approvals.get("user_can_approve") is not True:
            return None
        runner.run([*glab, "-X", "POST", f"{base}/approve", "-f", f"sha={sha}"])
    runner.run([*glab, "-X", "PUT", f"{base}/merge", "-f", f"sha={sha}", "-F", "should_remove_source_branch=true"])
    return Step.MERGED


def _ask_renovate(glab: list[str], base: str, description: str) -> Step | None:
    """Tick Renovate's rebase checkbox (that line only), once: already ticked, or not Renovate's, it waits."""
    if renovate.checkbox(description) != "unticked":
        return None
    runner.run([*glab, "-X", "PUT", base, "-f", f"description={renovate.tick(description)}"])
    return Step.RECREATE_ASKED
