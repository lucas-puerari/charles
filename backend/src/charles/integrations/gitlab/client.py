"""GitLab through ``glab``, on the host you are logged in to (e.g. a self-managed instance)."""

import re
import time
from typing import Any
from urllib.parse import quote

from charles.integrations import code_review
from charles.integrations import runner
from charles.integrations.base import Found
from charles.integrations.base import ProviderError
from charles.integrations.gitlab import renovate

PER_PAGE = 100
_LOGGED_IN = re.compile(r"Logged in to (\S+) as (\S+)")


def logged_in_hosts() -> dict[str, str]:
    """Hosts ``glab`` is logged in to, with the username on each."""
    # glab exits non-zero, printing to stderr, when any configured host is logged out; keep the good ones.
    return dict(_LOGGED_IN.findall(runner.run_all(["glab", "auth", "status"], timeout=30)))


# Merge statuses GitLab shows while it recomputes mergeability after the target moved: a guess, not an answer.
# Read on its own, an MR in one of them would leave the inbox until the next sync (no kind applies).
TRANSIENT_STATUSES = frozenset({"unchecked", "checking", "preparing", "approvals_syncing"})
RECHECK_S = 2.0
_sleep = time.sleep  # the wait before reading a rechecking MR again (tests replace it)
# Merge methods that take no MR behind its target: fast-forward, and merge commit with semi-linear history.
LINEAR_MERGE = frozenset({"ff", "rebase_merge"})


def effective_status(status: str | None, behind: object, merge_method: str | None) -> str | None:
    """The merge status to act on.

    In a project that merges linearly, an MR behind its target needs a rebase, whatever GitLab still says: it keeps
    an old ``mergeable`` until something makes it recheck, and refuses the merge.
    """
    if merge_method in LINEAR_MERGE and type(behind) is int and behind > 0 and status != "conflict":
        return "need_rebase"
    return status


_TOKEN_BOT = re.compile(r"^(project|group)_\d+_bot")  # users behind GitLab project/group access tokens


def is_trusted_bot(author: str, bots: list[str] | tuple[str, ...]) -> bool:
    """An author Charles may rebase and merge for on its own (``code_review.is_trusted_bot``)."""
    return code_review.is_trusted_bot(author, bots, _TOKEN_BOT)


def is_bot(mr: dict[str, Any], bots: list[str] | tuple[str, ...] = code_review.DEFAULT_BOTS) -> bool:
    """Dependency bots (``bots``, access-token bots), by author or source branch."""
    author = str((mr.get("author") or {}).get("username") or "")
    return code_review.is_bot(author, str(mr.get("source_branch") or ""), bots, _TOKEN_BOT)


_CI = {
    "success": "success",
    "failed": "failed",
    "running": "running",
    "pending": "running",
    "created": "running",
    "preparing": "running",
    "waiting_for_resource": "running",
    "scheduled": "running",
    "canceled": "canceled",
    "skipped": "skipped",
    "manual": "manual",
}


# To-do actions that are a comment for you, and how the inbox says why it waits for you.
_MENTION = {"mentioned": "mentioned", "directly_addressed": "addressed"}


def ci_status(raw: object) -> str | None:
    """GitLab pipeline status in Charles' vocabulary: success, failed, running, canceled, skipped, manual."""
    return _CI.get(str(raw)) if raw else None


def _project(mr: dict[str, Any]) -> str:
    return str(mr["references"]["full"]).rsplit("!", 1)[0].rsplit("#", 1)[0]


def approval_fields(response: object) -> dict[str, Any]:
    """Normalize approval state, even when GitLab returns incomplete or malformed data."""
    data = response if isinstance(response, dict) else {}
    required = data.get("approvals_required")
    left = data.get("approvals_left")
    approved = data.get("approved")
    users = data.get("approved_by")
    people = (
        [u["user"] for u in users if isinstance(u, dict) and isinstance(u.get("user"), dict)]
        if isinstance(users, list)
        else []
    )
    return {
        "approvals_required": required if type(required) is int else None,
        "approvals_left": left if type(left) is int else None,
        "approved": approved if isinstance(approved, bool) else None,
        "approved_by": [p["username"] for p in people if isinstance(p.get("username"), str)],
        # Full names, for initials and hover text; a user without one keeps their username.
        "approver_names": {
            p["username"]: p["name"]
            for p in people
            if isinstance(p.get("username"), str) and isinstance(p.get("name"), str) and p["name"].strip()
        },
    }


class GitLab:
    """GitLab via the ``glab`` CLI and its existing login."""

    def __init__(self, config: dict[str, Any]) -> None:
        """``config.host`` is the GitLab host (default gitlab.com); ``bot_authors`` who opens dependency updates."""
        self.host = str(config.get("host") or "gitlab.com")
        self._merge_methods: dict[object, str | None] = {}  # per project, read once per sync
        self.bots = code_review.bot_names(config, code_review.DEFAULT_BOTS)

    def _api(self, path: str) -> Any:  # ruff: ignore[any-type]
        return runner.run_json(["glab", "api", "--hostname", self.host, path])

    def whoami(self) -> str:
        """Username on the configured host."""
        return str(self._api("user")["username"])

    def approvals(self, mr: dict[str, Any]) -> dict[str, Any]:
        """Approval state of an MR for the current user: has approved, approvals still needed."""
        return self._api(f"projects/{mr['project_id']}/merge_requests/{mr['iid']}/approvals")  # type: ignore[no-any-return]

    def merge_method(self, project_id: object) -> str | None:
        """How the project merges (``merge``, ``rebase_merge``, ``ff``), read once; ``None`` if GitLab will not say."""
        if project_id not in self._merge_methods:
            try:
                method = self._api(f"projects/{project_id}").get("merge_method")
            except ProviderError:
                method = None
            self._merge_methods[project_id] = method if isinstance(method, str) else None
        return self._merge_methods[project_id]

    def health(self, mr: dict[str, Any]) -> dict[str, Any]:
        """CI, unresolved threads and what the MR detail says about size, branches and mergeability (two calls).

        Every field is shown in the inbox, and ``pipeline_id`` and ``merge_status`` decide which actions apply
        (retry the pipeline, rebase, merge).
        """
        base = f"projects/{mr['project_id']}/merge_requests/{mr['iid']}"
        detail = self._api(f"{base}?include_diverged_commits_count=true")
        if detail.get("detailed_merge_status") in TRANSIENT_STATUSES:
            _sleep(RECHECK_S)  # reading it started the recheck: once more, with GitLab's answer
            detail = self._api(f"{base}?include_diverged_commits_count=true")
        behind = detail.get("diverged_commits_count")
        discussions = self._api(f"{base}/discussions?per_page={PER_PAGE}")
        open_threads = sum(
            1 for d in discussions if any(n.get("resolvable") and not n.get("resolved") for n in d.get("notes") or [])
        )
        pipeline = detail.get("head_pipeline") or {}
        changes = str(detail.get("changes_count") or "").rstrip("+")
        return {
            "ci": ci_status(pipeline.get("status")),
            "threads": open_threads,
            "pipeline_id": pipeline.get("id"),
            "pipeline_url": pipeline.get("web_url"),
            "files": int(changes) if changes.isdigit() else None,
            "merge_status": effective_status(
                detail.get("detailed_merge_status") or mr.get("detailed_merge_status"),
                behind,
                self.merge_method(mr["project_id"]),
            ),
            "behind": behind if type(behind) is int else None,
            "conflicts": bool(detail.get("has_conflicts") or mr.get("has_conflicts")),
            # Renovate's rebase checkbox: ``unticked`` (it can be asked), ``ticked`` (asked), ``None`` (not Renovate).
            "renovate_rebase": renovate.checkbox(detail.get("description")),
            "source_branch": mr.get("source_branch"),
            "target_branch": mr.get("target_branch"),
            "labels": [str(label) for label in mr.get("labels") or []],
            "created_at": mr.get("created_at"),
        }

    def fetch(self) -> list[Found]:
        """MRs to review, own MRs needing action, assigned issues."""
        me = self.whoami()
        found: list[Found] = []
        reviews = self._api(f"merge_requests?scope=all&state=opened&reviewer_username={quote(me)}&per_page={PER_PAGE}")
        for mr in reviews:
            # GitLab ignores ``not[approved_by_usernames]`` on some editions, so approvals are checked per MR.
            if mr.get("draft"):
                continue
            try:
                approvals = self.approvals(mr)
            except ProviderError:
                approvals = {}
            you_approved = isinstance(approvals, dict) and approvals.get("user_has_approved") is True
            bot = is_bot(mr, self.bots)
            # Approving ends your review of someone's MR; a dependency update still needs you to rebase or merge it.
            if you_approved and not bot:
                continue
            found.append(
                Found(
                    "review_requested",
                    mr["references"]["full"],
                    mr["title"],
                    mr["web_url"],
                    _project(mr),
                    {
                        "author": (mr.get("author") or {}).get("username"),
                        "updated_at": mr.get("updated_at"),
                        "bot": bot,
                        "you_approved": you_approved,
                        **approval_fields(approvals),
                        **self.health(mr),
                    },
                )
            )
        for mr in self._api(f"merge_requests?scope=created_by_me&state=opened&per_page={PER_PAGE}"):
            found.extend(self._classify_own(mr))
        found.extend(self.mentions())
        for issue in self._api(f"issues?scope=assigned_to_me&state=opened&per_page={PER_PAGE}"):
            found.append(
                Found(
                    "issue_assigned",
                    issue["references"]["full"],
                    issue["title"],
                    issue["web_url"],
                    _project(issue),
                    {
                        "updated_at": issue.get("updated_at"),
                        "author": (issue.get("author") or {}).get("username"),
                        "labels": [str(label) for label in issue.get("labels") or []],
                        "due": issue.get("due_date"),
                    },
                )
            )
        return found

    def mentions(self) -> list[Found]:
        """Comments that mention you, from your pending GitLab to-dos, on merge requests and issues still open.

        One call. To-dos on merged or closed work are left out: GitLab keeps them pending until you mark them
        done, so they pile up long after anyone waits for an answer.
        """
        found: list[Found] = []
        for todo in self._api(f"todos?state=pending&per_page={PER_PAGE}"):
            target = todo.get("target") or {}
            if todo.get("action_name") not in _MENTION or target.get("state") != "opened":
                continue
            sep = "!" if todo.get("target_type") == "MergeRequest" else "#"
            project = str((todo.get("project") or {}).get("path_with_namespace") or "")
            ref = f"{sep}{target.get('iid')}"
            body = " ".join(str(todo.get("body") or "").split())
            found.append(
                Found(
                    "gitlab_mention",
                    f"todo:{todo['id']}",
                    body[:200] or str(target.get("title") or "Mention"),
                    todo.get("target_url"),
                    project or None,
                    {
                        "author": (todo.get("author") or {}).get("username"),
                        "updated_at": todo.get("created_at"),
                        "page": f"{ref} {target.get('title') or ''}".strip(),
                        "why": _MENTION[str(todo.get("action_name"))],
                    },
                )
            )
        return found

    def _classify_own(self, mr: dict[str, Any]) -> list[Found]:
        ref, project = mr["references"]["full"], _project(mr)
        health = self.health(mr)
        status = health["merge_status"]  # the detail's, read just now: fresher than the list's
        # One approvals call per open own MR stays within GitLab's rate limit.
        try:
            approvals = self.approvals(mr)
        except ProviderError:
            approvals = {}
        base = {"updated_at": mr.get("updated_at"), "draft": mr.get("draft"), **health, **approval_fields(approvals)}

        def item(kind: str) -> Found:
            return Found(kind, ref, mr["title"], mr["web_url"], project, base)

        out: list[Found] = []
        if health["ci"] == "failed":
            out.append(item("checks_failed"))
        if mr.get("has_conflicts") or status in {"conflict", "need_rebase"}:
            out.append(item("merge_conflict"))
        if mr.get("blocking_discussions_resolved") is False:
            out.append(item("changes_requested"))
        if status == "mergeable" and not mr.get("draft"):
            out.append(item("ready_to_merge"))
        return out
