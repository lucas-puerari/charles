"""Fast actions on a merge request through ``glab``, as you: approve, merge, rebase, retry the pipeline.

Every one writes to GitLab, so the UI asks for confirmation first. ``ref`` is ``group/project!iid``.
"""

from urllib.parse import quote

from charles.core.exceptions import DomainValidationError
from charles.integrations import runner
from charles.integrations.base import ProviderError
from charles.integrations.gitlab import renovate

# Why GitLab will not merge now (``detailed_merge_status``): it answers the merge with a bare 405 instead.
_BLOCKED = {
    "ci_still_running": "its pipeline is still running",
    "ci_must_pass": "its pipeline has to pass first",
    "not_approved": "it still needs approvals",
    "discussions_not_resolved": "it has unresolved threads",
    "draft_status": "it is a draft",
    "conflict": "it has conflicts",
    "need_rebase": "it needs a rebase onto its target",
    "not_open": "it is not open",
    "requested_changes": "a reviewer requested changes",
    "blocked_status": "another merge request blocks it",
}


def _split(ref: str, sep: str) -> tuple[str, str]:
    path, _, number = ref.rpartition(sep)
    if not path or not number.isdigit():
        raise DomainValidationError(f"Unexpected reference {ref!r}")
    return path, number


def _target(host: str, ref: str) -> tuple[list[str], str, str]:
    """The ``glab api`` argv prefix, the URL-encoded project and the merge request's API path."""
    project, iid = _split(ref, "!")
    encoded = quote(project, safe="")
    return ["glab", "api", "--hostname", host], encoded, f"projects/{encoded}/merge_requests/{iid}"


def _approve(glab: list[str], base: str, *, required: bool, sha: str | None = None) -> None:
    """Approve unless already done.

    GitLab answers a second approval, or one you may not give, with 401: check first, so the action is
    idempotent and a refusal says why instead of looking like a login problem.
    ``required``: refusing is an error (an approval); otherwise (a merge) it is skipped.
    ``sha``: approve only that head (GitLab answers 409 when the branch moved since).
    """
    approvals = runner.run_json([*glab, f"{base}/approvals"])
    if approvals.get("user_has_approved"):
        return
    if approvals.get("user_can_approve") is False:
        if required:
            raise DomainValidationError(
                "GitLab does not let you approve this merge request (yours, or not an eligible approver)"
            )
        return
    runner.run([*glab, "-X", "POST", f"{base}/approve", *(["-f", f"sha={sha}"] if sha else [])])


def approve(host: str, ref: str, *, sha: str | None = None) -> None:
    """Approve the merge request (nothing to do when you already have); ``sha``: only while that is its head.

    A ``ref`` that is not a merge request, or an approval GitLab does not let you give, is a ``DomainValidationError``.
    A head that moved past ``sha`` is GitLab's refusal, a ``ProviderError``.
    """
    glab, _, base = _target(host, ref)
    _approve(glab, base, required=True, sha=sha)


def merge(host: str, ref: str, *, approve_first: bool) -> None:
    """Merge (``approve_first``: approve first when you may, e.g. a green dependency update you review).

    The scheduled Reviewer merges dependency updates too: one already merged is not an error.
    """
    glab, _, base = _target(host, ref)
    if approve_first:
        _approve(glab, base, required=False)
    mr = runner.run_json([*glab, base])
    if mr.get("state") == "merged":
        return
    status = str(mr.get("detailed_merge_status") or "")
    if status in _BLOCKED:
        raise DomainValidationError(f"GitLab cannot merge {ref} yet: {_BLOCKED[status]}")
    # The head just read: GitLab refuses the merge if the branch moved since (a commit nobody saw).
    head = ["-f", f"sha={mr['sha']}"] if mr.get("sha") else []
    try:
        runner.run([*glab, "-X", "PUT", f"{base}/merge", *head])
    except ProviderError as exc:
        # A status not listed above, or one that changed since it was read.
        if "405" not in str(exc):
            raise
        raise DomainValidationError(f"GitLab refused to merge {ref} ({status or 'status unknown'})") from exc


def rebase(host: str, ref: str) -> None:
    """Rebase the source branch onto the target."""
    glab, _, base = _target(host, ref)
    runner.run([*glab, "-X", "PUT", f"{base}/rebase"])


def ask_renovate(host: str, ref: str) -> None:
    """Ask Renovate to recreate its branch on the target (its rebase checkbox); nothing when already asked.

    A merge request without the checkbox (not Renovate's) is a ``DomainValidationError``.
    """
    glab, _, base = _target(host, ref)
    description = str(runner.run_json([*glab, base]).get("description") or "")
    state = renovate.checkbox(description)
    if state is None:
        raise DomainValidationError("This merge request has no Renovate rebase checkbox")
    if state == "unticked":
        runner.run([*glab, "-X", "PUT", base, "-f", f"description={renovate.tick(description)}"])


def retry_pipeline(host: str, ref: str, pipeline_id: int) -> None:
    """Run the failed jobs of the pipeline again."""
    glab, encoded, _ = _target(host, ref)
    runner.run([*glab, "-X", "POST", f"projects/{encoded}/pipelines/{pipeline_id}/retry"])
