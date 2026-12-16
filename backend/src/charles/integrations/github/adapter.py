"""GitHub's adapter: pull requests and issues through the ``gh`` login, on github.com or a GitHub Enterprise host."""

from collections.abc import Mapping
import re
from typing import Any

from charles.integrations.adapter import Adapter
from charles.integrations.adapter import ItemRef
from charles.integrations.adapter import Presentation
from charles.integrations.adapter import short_ref
from charles.integrations.base import Integration
from charles.integrations.base import ProviderError
from charles.integrations.base import Thread
from charles.integrations.base import ThreadWording
from charles.integrations.code_review import code_review_actions
from charles.integrations.github import actions
from charles.integrations.github import client

# https://<host>/<owner>/<repo>/pull/<n>[/files][?…][#discussion_r<id> | #issuecomment-<id> | #pullrequestreview-<id>]
_THREAD = re.compile(r"^https://(?P<host>[^/\s]+)/(?P<repo>[^/\s]+/[^/\s#?]+)/pull/(?P<number>\d+)(?:[/?#]\S*)?$")
_ANCHOR = re.compile(r"#((?:discussion_r|issuecomment-|pullrequestreview-)\d+)$")


def parse_thread(url: str) -> Thread | None:
    """The GitHub pull request thread of a URL, or None when it is not one."""
    match = _THREAD.match(url)
    if match is None:
        return None
    host, repo, number = match.group("host").lower(), match.group("repo"), match.group("number")
    anchor = _ANCHOR.search(url)
    note = anchor.group(1) if anchor else ""
    return Thread(
        source="github",
        project=repo,
        ref=f"{repo}#{number}",
        url=f"https://{host}/{repo}/pull/{number}{f'#{note}' if note else ''}",
        key=f"github:{host}/{repo.lower()}#{number}#{note}",
    )


class GitHubAdapter(Adapter):
    """Pull requests to review or fix, assigned issues and mentions, on the host ``gh`` is logged in to."""

    cli = "gh"

    thread_wording = ThreadWording(
        "pull request",
        "Do what the answer asks, with the rules you have for this pull request: put the worktree on the PR "
        "head, change the code, run the checks, commit, push, then reply in the thread "
        "(`Fixed in <short sha>: ...`) and resolve it.\n",
    )

    def client(self, config: dict[str, Any]) -> Integration:
        """Polls pull requests, issues and notifications."""
        return client.GitHub(config)

    def identify(self, config: dict[str, Any]) -> dict[str, Any]:
        """The host (the one set, else github.com if logged in there, else the first) and the login on it."""
        hosts = client.logged_in_hosts()
        default = client.DEFAULT_HOST if client.DEFAULT_HOST in hosts else (min(hosts) if hosts else None)
        host = config.get("host") or default
        if host not in hosts:
            raise ProviderError(f"gh is not logged in to {host or 'any host'}", "PROVIDER_AUTH")
        return {"hosts": sorted(hosts), "host": host, "account": hosts[host]}

    def unauthenticated(self, config: dict[str, Any]) -> dict[str, Any]:  # ruff: ignore[unused-method-parameter]
        """The hosts ``gh`` is logged in to, to pick another one."""
        return {"hosts": sorted(client.logged_in_hosts())}

    def actions(self, kind: str, payload: Mapping[str, Any]) -> list[str]:
        """Approve, merge, update the branch, re-run failed checks (see ``code_review_actions``)."""
        return code_review_actions(kind, payload, can_retry=bool(payload.get("head_sha")))

    def perform(
        self, item: ItemRef, action: str, config: dict[str, Any], *, status: str | None, text: str | None
    ) -> None:
        """Run the action through ``gh api`` on the provider's host."""
        host = str(config.get("host") or client.DEFAULT_HOST)
        if action == "approve":
            actions.approve(host, item.ref)
        elif action == "merge":
            actions.merge(host, item.ref, approve_first=item.kind == "review_requested")
        elif action == "rebase":
            actions.rebase(host, item.ref)
        elif action == "retry_pipeline":
            actions.retry_pipeline(host, item.ref, str(item.payload["head_sha"]))
        else:
            super().perform(item, action, config, status=status, text=text)

    def present(self, kind: str, ref: str, payload: Mapping[str, Any]) -> Presentation:  # ruff: ignore[unused-method-parameter]
        """``#12``; the items of one pull request share a row (issues and mentions do not)."""
        is_pr = kind != "issue_assigned" and not ref.startswith("notification:")
        return Presentation(short_ref=short_ref(ref), group_key=f"github:{ref}" if is_pr and short_ref(ref) else None)

    def parse_thread(self, url: str) -> Thread | None:
        """A pull request thread on any GitHub host."""
        return parse_thread(url)
