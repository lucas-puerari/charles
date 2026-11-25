"""GitHub through ``gh``, on the host you are logged in to (github.com or GitHub Enterprise Server).

Pull requests come from GraphQL searches (one call each, with checks, reviews, threads and merge state);
mentions from your unread notifications. Items use the same kinds and payload fields as GitLab's, so the
inbox, its actions and the agent prompts work the same: ``ref`` is ``owner/repo#<number>``.
"""

import re
from typing import Any

from charles.integrations import code_review
from charles.integrations import runner
from charles.integrations.base import Found

DEFAULT_HOST = "github.com"
PAGE = 50
# "Logged in to github.com account octo (keyring)"; older gh: "Logged in to github.com as octo".
_LOGGED_IN = re.compile(r"Logged in to (\S+) (?:account|as) (\S+)")
_APP_BOT = re.compile(r"^[\w.-]+\[bot\]$")  # GitHub Apps (renovate[bot], dependabot[bot])
# API URL of a notification's subject: …/repos/<owner>/<repo>/(pulls|issues)/<number>
_SUBJECT = re.compile(r"/repos/(?P<repo>[^/]+/[^/]+)/(?P<type>pulls|issues)/(?P<number>\d+)$")

_PR_FIELDS = """
  number title url isDraft updatedAt createdAt changedFiles headRefName baseRefName headRefOid
  mergeable mergeStateStatus reviewDecision
  repository { nameWithOwner }
  author { login }
  labels(first: 20) { nodes { name } }
  reviewThreads(first: 100) { nodes { isResolved } }
  latestReviews(first: 20) { nodes { state author { login } } }
  commits(last: 1) { nodes { commit { statusCheckRollup { state } } } }
"""
_SEARCH = (
    f"query($q: String!) {{ search(query: $q, type: ISSUE, first: {PAGE}) {{ nodes {{"
    f" ... on PullRequest {{ {_PR_FIELDS} }}"
    " ... on Issue { number title url updatedAt repository { nameWithOwner } author { login }"
    " labels(first: 20) { nodes { name } } } } } }"
)

# statusCheckRollup.state in Charles' vocabulary (the same as GitLab's pipelines).
_CI = {
    "SUCCESS": "success",
    "FAILURE": "failed",
    "ERROR": "failed",
    "PENDING": "running",
    "EXPECTED": "running",
}
# mergeStateStatus in GitLab's ``detailed_merge_status`` vocabulary, which the inbox and its actions read.
_MERGE_STATUS = {
    "CLEAN": "mergeable",
    "HAS_HOOKS": "mergeable",
    "UNSTABLE": "unstable",  # non-required checks failing: GitHub would merge it, Charles does not offer to
    "BEHIND": "need_rebase",
    "DIRTY": "conflict",
    "BLOCKED": "blocked",
    "DRAFT": "draft",
}
_MENTION = {"mention": "mentioned", "team_mention": "mentioned"}


def logged_in_hosts() -> dict[str, str]:
    """Hosts ``gh`` is logged in to, with the account on each."""
    # gh exits non-zero when any configured host is logged out; keep the good ones.
    return dict(_LOGGED_IN.findall(runner.run_all(["gh", "auth", "status"], timeout=30)))


def html_url(api_url: str, host: str) -> str | None:
    """The web page of a notification subject's API URL (``…/repos/o/r/pulls/12`` -> ``https://host/o/r/pull/12``)."""
    match = _SUBJECT.search(api_url)
    if match is None:
        return None
    kind = "pull" if match.group("type") == "pulls" else "issues"
    return f"https://{host}/{match.group('repo')}/{kind}/{match.group('number')}"


def _nodes(value: object) -> list[dict[str, Any]]:
    nodes = value.get("nodes") if isinstance(value, dict) else None
    return [n for n in nodes or [] if isinstance(n, dict)]


def _login(node: dict[str, Any]) -> str | None:
    author = node.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    return str(login) if login else None


class GitHub:
    """GitHub via the ``gh`` CLI and its existing login."""

    def __init__(self, config: dict[str, Any]) -> None:
        """``config.host`` is the GitHub host (default github.com); ``bot_authors`` who opens dependency updates."""
        self.host = str(config.get("host") or DEFAULT_HOST)
        self.bots = code_review.bot_names(config, code_review.DEFAULT_BOTS)

    def _api(self, *args: str) -> Any:  # ruff: ignore[any-type]
        return runner.run_json(["gh", "api", "--hostname", self.host, *args])

    def whoami(self) -> str:
        """Login on the configured host."""
        return str(self._api("user")["login"])

    def search(self, query: str) -> list[dict[str, Any]]:
        """Open pull requests or issues matching ``query`` (GitHub search syntax), with what the inbox shows."""
        data = self._api("graphql", "-f", f"query={_SEARCH}", "-f", f"q={query} is:open archived:false")
        # A hit that is neither a pull request nor an issue matches no fragment and comes back empty.
        return [n for n in _nodes(((data or {}).get("data") or {}).get("search")) if n.get("number")]

    def is_bot(self, pr: dict[str, Any]) -> bool:
        """Dependency updates, by author (an app bot or one of ``bot_authors``) or source branch."""
        author = _login(pr) or ""
        return code_review.is_bot(author, str(pr.get("headRefName") or ""), self.bots, _APP_BOT)

    def health(self, pr: dict[str, Any]) -> dict[str, Any]:
        """Checks, unresolved threads, approvals and merge state, in the payload vocabulary GitLab items use."""
        commits = _nodes(pr.get("commits"))
        rollup = ((commits[0].get("commit") or {}).get("statusCheckRollup") or {}) if commits else {}
        approved_by = [
            login
            for r in _nodes(pr.get("latestReviews"))
            if r.get("state") == "APPROVED" and (login := _login(r)) is not None
        ]
        merge_status = _MERGE_STATUS.get(str(pr.get("mergeStateStatus")))
        files = pr.get("changedFiles")
        return {
            "ci": _CI.get(str(rollup.get("state"))) if rollup else None,
            "threads": sum(1 for t in _nodes(pr.get("reviewThreads")) if t.get("isResolved") is False),
            "threads_total": len(_nodes(pr.get("reviewThreads"))),
            "head_sha": pr.get("headRefOid"),
            "pipeline_url": f"{pr['url']}/checks" if rollup else None,
            "files": files if type(files) is int else None,
            "merge_status": merge_status,
            "behind": None,  # GitHub says whether a branch is behind (merge_status), not by how much
            "conflicts": pr.get("mergeable") == "CONFLICTING",
            "source_branch": pr.get("headRefName"),
            "target_branch": pr.get("baseRefName"),
            "labels": [str(n.get("name")) for n in _nodes(pr.get("labels")) if n.get("name")],
            "created_at": pr.get("createdAt"),
            "approved": pr.get("reviewDecision") == "APPROVED",
            "approved_by": approved_by,
            "approvals_required": None,
            "approvals_left": None,
            "review_decision": pr.get("reviewDecision"),
        }

    def fetch(self) -> list[Found]:
        """Pull requests to review, own pull requests needing action, assigned issues, mentions."""
        found: list[Found] = []
        for pr in self.search("is:pr review-requested:@me draft:false"):
            payload = {"author": _login(pr), "updated_at": pr.get("updatedAt"), "bot": self.is_bot(pr)}
            found.append(self._found("review_requested", pr, {**payload, **self.health(pr)}))
        for pr in self.search("is:pr author:@me"):
            found.extend(self._classify_own(pr))
        for issue in self.search("is:issue assignee:@me"):
            payload = {
                "updated_at": issue.get("updatedAt"),
                "author": _login(issue),
                "labels": [str(n.get("name")) for n in _nodes(issue.get("labels")) if n.get("name")],
            }
            found.append(self._found("issue_assigned", issue, payload))
        found.extend(self.mentions())
        return found

    def _found(self, kind: str, node: dict[str, Any], payload: dict[str, Any]) -> Found:
        repo = str((node.get("repository") or {}).get("nameWithOwner") or "")
        return Found(kind, f"{repo}#{node['number']}", str(node["title"]), node.get("url"), repo or None, payload)

    def _classify_own(self, pr: dict[str, Any]) -> list[Found]:
        health = self.health(pr)
        payload = {"author": _login(pr), "updated_at": pr.get("updatedAt"), "draft": pr.get("isDraft"), **health}
        out: list[Found] = []
        if health["ci"] == "failed":
            out.append(self._found("checks_failed", pr, payload))
        if health["conflicts"] or health["merge_status"] in {"conflict", "need_rebase"}:
            out.append(self._found("merge_conflict", pr, payload))
        if pr.get("reviewDecision") == "CHANGES_REQUESTED" or health["threads"]:
            out.append(self._found("changes_requested", pr, payload))
        if health["merge_status"] == "mergeable" and not pr.get("isDraft"):
            out.append(self._found("ready_to_merge", pr, payload))
        return out

    def mentions(self) -> list[Found]:
        """Unread notifications that mention you (or your team) on pull requests and issues. One call.

        Reading them on GitHub marks them read, and they leave the inbox at the next poll.
        """
        found: list[Found] = []
        for note in self._api("notifications?participating=true&per_page=50") or []:
            subject = note.get("subject") or {}
            if note.get("reason") not in _MENTION or subject.get("type") not in {"PullRequest", "Issue"}:
                continue
            repo = str((note.get("repository") or {}).get("full_name") or "")
            url = html_url(str(subject.get("url") or ""), self.host)
            number = url.rsplit("/", 1)[-1] if url else ""
            found.append(
                Found(
                    "github_mention",
                    f"notification:{note['id']}",
                    str(subject.get("title") or "Mention"),
                    url,
                    repo or None,
                    {
                        "updated_at": note.get("updated_at"),
                        "page": f"#{number} {subject.get('title') or ''}".strip() if number else None,
                        "why": _MENTION[str(note.get("reason"))],
                    },
                )
            )
        return found
