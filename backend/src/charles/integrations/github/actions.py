"""Fast actions on a pull request through ``gh api``, as you: approve, merge, update the branch, re-run checks.

Every one writes to GitHub, so the UI asks for confirmation first. ``ref`` is ``owner/repo#<number>``.
"""

from charles.core.exceptions import DomainValidationError
from charles.integrations import runner
from charles.integrations.base import ProviderError


def _target(host: str, ref: str) -> tuple[list[str], str, str]:
    """The ``gh api`` argv prefix, the repository's API path and the pull request's."""
    repo, _, number = ref.rpartition("#")
    if repo.count("/") != 1 or not number.isdigit():
        raise DomainValidationError(f"Unexpected reference {ref!r}")
    return ["gh", "api", "--hostname", host], f"repos/{repo}", f"repos/{repo}/pulls/{number}"


def _approve(gh: list[str], pull: str, *, required: bool) -> None:
    """Approve unless your latest review already does.

    GitHub refuses an approval of your own pull request: an error for an approval (``required``), skipped
    before a merge.
    """
    me = runner.run_json([*gh, "user"])["login"]
    reviews = runner.run_json([*gh, f"{pull}/reviews?per_page=100"]) or []
    mine = [r for r in reviews if (r.get("user") or {}).get("login") == me and r.get("state") != "COMMENTED"]
    if mine and mine[-1].get("state") == "APPROVED":
        return
    try:
        runner.run([*gh, "-X", "POST", f"{pull}/reviews", "-f", "event=APPROVE"])
    except ProviderError as exc:
        if required:
            raise DomainValidationError(f"GitHub did not take the approval: {exc.message}") from exc


def approve(host: str, ref: str) -> None:
    """Approve the pull request (nothing to do when your latest review already approves it)."""
    gh, _, pull = _target(host, ref)
    _approve(gh, pull, required=True)


def merge(host: str, ref: str, *, approve_first: bool) -> None:
    """Merge with the repository's default method (``approve_first``: approve first when you may).

    One already merged is not an error: a scheduled agent may have merged it.
    """
    gh, _, pull = _target(host, ref)
    if approve_first:
        _approve(gh, pull, required=False)
    if runner.run_json([*gh, pull]).get("merged"):
        return
    runner.run([*gh, "-X", "PUT", f"{pull}/merge"])


def rebase(host: str, ref: str) -> None:
    """Bring the branch up to date with its base (GitHub's "Update branch")."""
    gh, _, pull = _target(host, ref)
    runner.run([*gh, "-X", "PUT", f"{pull}/update-branch"])


def retry_pipeline(host: str, ref: str, head_sha: str) -> None:
    """Re-run the failed jobs of every failed workflow run on the head commit.

    Raises:
        DomainValidationError: No failed workflow run (checks from other apps cannot be re-run from here).
    """
    gh, repo, _ = _target(host, ref)
    runs = (runner.run_json([*gh, f"{repo}/actions/runs?head_sha={head_sha}&status=failure"]) or {}).get(
        "workflow_runs"
    ) or []
    if not runs:
        raise DomainValidationError("No failed GitHub Actions run on this commit to re-run")
    for run in runs:
        runner.run([*gh, "-X", "POST", f"{repo}/actions/runs/{run['id']}/rerun-failed-jobs"])
