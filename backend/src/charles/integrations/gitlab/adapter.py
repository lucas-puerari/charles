"""GitLab's adapter: merge requests and issues through the ``glab`` login, on any host."""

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
from charles.integrations.gitlab import actions
from charles.integrations.gitlab import client

# https://<host>/<group/.../project>/-/merge_requests/<iid>[/diffs][?…][#note_<id>]
_THREAD = re.compile(r"^https://(?P<host>[^/\s]+)/(?P<project>[^\s#?]+?)/-/merge_requests/(?P<iid>\d+)(?:[/?#]\S*)?$")
_NOTE = re.compile(r"#note_(\d+)$")
_MR = re.compile(r"![0-9]+$")


def parse_thread(url: str) -> Thread | None:
    """The GitLab merge request thread of a URL, or None when it is not one."""
    match = _THREAD.match(url)
    if match is None:
        return None
    host, project, iid = match.group("host").lower(), match.group("project"), match.group("iid")
    note = _NOTE.search(url)
    anchor = f"#note_{note.group(1)}" if note else ""
    return Thread(
        source="gitlab",
        project=project,
        ref=f"{project}!{iid}",
        url=f"https://{host}/{project}/-/merge_requests/{iid}{anchor}",
        key=f"gitlab:{host}/{project.lower()}!{iid}#{note.group(1) if note else ''}",
    )


class GitLabAdapter(Adapter):
    """Merge requests to review or fix, assigned issues and mentions, on the host ``glab`` is logged in to."""

    cli = "glab"

    thread_wording = ThreadWording(
        "merge request",
        "Do what the answer asks, with the rules you have for this merge request: put the worktree on the MR "
        "head, change the code, run the checks, commit, push, then reply in the thread "
        "(`Fixed in <short sha>: ...`) and resolve it.\n",
    )

    def client(self, config: dict[str, Any]) -> Integration:
        """Polls merge requests, issues and to-dos."""
        return client.GitLab(config)

    def identify(self, config: dict[str, Any]) -> dict[str, Any]:
        """The host (the one set, else the first logged in) and the username on it."""
        hosts = client.logged_in_hosts()
        host = config.get("host") or (min(hosts) if hosts else None)
        if host not in hosts:
            raise ProviderError(f"glab is not logged in to {host or 'any host'}", "PROVIDER_AUTH")
        return {"hosts": sorted(hosts), "host": host, "account": hosts[host]}

    def unauthenticated(self, config: dict[str, Any]) -> dict[str, Any]:  # ruff: ignore[unused-method-parameter]
        """The hosts ``glab`` is logged in to, to pick another one."""
        return {"hosts": sorted(client.logged_in_hosts())}

    def actions(self, kind: str, payload: Mapping[str, Any]) -> list[str]:
        """Approve, merge, rebase, retry the pipeline (see ``code_review_actions``)."""
        return code_review_actions(kind, payload, can_retry=bool(payload.get("pipeline_id")))

    def perform(
        self, item: ItemRef, action: str, config: dict[str, Any], *, status: str | None, text: str | None
    ) -> None:
        """Run the action through ``glab`` on the provider's host."""
        host = str(config.get("host") or "gitlab.com")
        if action == "approve":
            actions.approve(host, item.ref)
        elif action == "merge":
            actions.merge(host, item.ref, approve_first=item.kind == "review_requested")
        elif action == "rebase":
            actions.rebase(host, item.ref)
        elif action == "retry_pipeline":
            actions.retry_pipeline(host, item.ref, int(item.payload["pipeline_id"]))
        elif action == "recreate":
            actions.ask_renovate(host, item.ref)
        else:
            super().perform(item, action, config, status=status, text=text)

    def present(self, kind: str, ref: str, payload: Mapping[str, Any]) -> Presentation:  # ruff: ignore[unused-method-parameter]
        """``!12`` or ``#7``; the items of one merge request share a row."""
        return Presentation(short_ref=short_ref(ref), group_key=f"gitlab:{ref}" if _MR.search(ref) else None)

    def parse_thread(self, url: str) -> Thread | None:
        """A merge request thread on any GitLab host."""
        return parse_thread(url)
