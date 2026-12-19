"""Supported providers and the kinds of inbox items they report: the data every other layer reads.

A provider is described here once (what it is, its settings, the item kinds it reports, what agents need to
work with it); what it does through its CLI lives in its adapter (``charles/integrations/registry.py``). Core
modules read these specs instead of naming providers, so a new provider is a spec, an adapter and, when its
settings need pickers, a settings component in the console.
"""

from collections.abc import Callable
from collections.abc import Iterable
from dataclasses import dataclass

CATEGORIES = {
    "code_host": "Code",
    "tasks": "Tasks",
    "docs": "Documentation",
}

# What an item asks of you, which decides its inbox section: fix or merge your own work, review someone
# else's, answer a comment, work on a task (sectioned by its status), or other work assigned to you.
WORK = frozenset({"author", "reviewer", "reply", "task", "assigned"})
# The inbox tab an item shows in.
TABS = frozenset({"code", "tasks", "mentions"})


@dataclass(frozen=True)
class ItemKind:
    """A kind of inbox item, whichever provider reports it.

    ``urgency``: lower first. ``blocking``: it blocks your own work.
    """

    key: str
    label: str
    session_label: str
    urgency: int
    work: str
    tab: str
    blocking: bool = False


def _own_work(key: str, label: str, session_label: str, urgency: int, *, blocking: bool = True) -> ItemKind:
    """Your own change request needs you: it blocks your work (unless it is ready) and a run ends it."""
    return ItemKind(key, label, session_label, urgency, "author", "code", blocking=blocking)


ITEM_KINDS: dict[str, ItemKind] = {
    k.key: k
    for k in (
        _own_work("checks_failed", "Checks failing", "Fix pipeline", 0),
        _own_work("changes_requested", "Changes requested", "Address threads", 1),
        _own_work("merge_conflict", "Merge conflict", "Resolve conflicts", 2),
        _own_work("ready_to_merge", "Ready to merge", "Start session", 3, blocking=False),
        ItemKind("review_requested", "Review requested", "Review", 4, "reviewer", "code"),
        ItemKind("issue_assigned", "Issue assigned", "Work on it", 5, "assigned", "code"),
        ItemKind("notion_comment", "Comment for you", "Draft a reply", 6, "reply", "mentions"),
        ItemKind("gitlab_mention", "Mention", "Answer", 6, "reply", "mentions"),
        ItemKind("github_mention", "Mention", "Answer", 6, "reply", "mentions"),
        ItemKind("notion_task", "Assigned to you", "Work on it", 7, "task", "tasks"),
    )
}


@dataclass(frozen=True)
class Requirement:
    """Settings that must all be set before the provider can be turned on, and what to tell the user if not."""

    keys: tuple[str, ...]
    problem: str


@dataclass(frozen=True)
class DocsContext:
    """Where a documentation provider keeps the page agents get as context, and how they can read it."""

    title_key: str
    url_key: str
    how: str


@dataclass(frozen=True)
class Spec:
    """A provider Charles knows how to talk to.

    ``bucket``: the rate limit it counts against (providers sharing a CLI login share one).
    ``config_keys``: the settings it accepts. ``recheck_keys``: settings whose change means the CLI login must
    be checked again (the host). ``workspace_keys``: the settings that name what it reads (first set wins).
    ``run_tools``: permission rules an agent run needs to write to it (a CLI with permission prompts).
    """

    kind: str
    name: str
    category: str
    cli: str
    description: str
    install_hint: str
    login_hint: str
    brand: str
    bucket: str
    rate_limit: str
    config_keys: frozenset[str] = frozenset()
    requirements: tuple[Requirement, ...] = ()
    recheck_keys: frozenset[str] = frozenset()
    workspace_keys: tuple[str, ...] = ()
    item_kinds: tuple[str, ...] = ()
    run_tools: tuple[str, ...] = ()
    docs: DocsContext | None = None


CATALOG: list[Spec] = [
    Spec(
        "gitlab",
        "GitLab",
        "code_host",
        "glab",
        "Merge requests waiting for your review, your MRs with failed pipelines, open threads or conflicts, "
        "assigned issues.",
        "brew install glab",
        "glab auth login --hostname <host>",
        brand="gitlab",
        bucket="gitlab",
        rate_limit="1200/h",
        # ``auto_merge_bots``: Charles closes, rebases, fixes and merges trusted bots' updates (``app/bots.py``).
        config_keys=frozenset({"host", "bot_authors", "auto_merge_bots"}),
        recheck_keys=frozenset({"host"}),
        workspace_keys=("host",),
        item_kinds=(
            "review_requested",
            "checks_failed",
            "changes_requested",
            "merge_conflict",
            "ready_to_merge",
            "issue_assigned",
            "gitlab_mention",
        ),
        run_tools=("Bash(glab api:*)",),
    ),
    Spec(
        "github",
        "GitHub",
        "code_host",
        "gh",
        "Pull requests waiting for your review, your PRs with failed checks, requested changes or conflicts, "
        "assigned issues, mentions.",
        "brew install gh",
        "gh auth login --hostname <host>",
        brand="github",
        bucket="github",
        rate_limit="4000/h",  # GitHub allows 5000 REST calls an hour per user
        config_keys=frozenset({"host", "bot_authors"}),
        recheck_keys=frozenset({"host"}),
        workspace_keys=("host",),
        item_kinds=(
            "review_requested",
            "checks_failed",
            "changes_requested",
            "merge_conflict",
            "ready_to_merge",
            "issue_assigned",
            "github_mention",
        ),
        run_tools=("Bash(gh api:*)",),
    ),
    Spec(
        "notion_tasks",
        "Notion",
        "tasks",
        description="Tasks assigned to you in the statuses you choose, and comment threads on them waiting for "
        "your answer.",
        bucket="notion",
        rate_limit="150/m",  # Notion averages 3 requests/s per integration
        config_keys=frozenset(
            {"source_id", "source_title", "status_property", "status_type", "statuses", "assignee_property"}
        ),
        requirements=(
            Requirement(("source_id", "statuses"), "Choose the task database and the statuses to follow"),
            Requirement(("assignee_property",), "Choose the property that says who a task is assigned to"),
        ),
        workspace_keys=("source_title",),
        item_kinds=("notion_task", "notion_comment"),
        cli="ntn",
        install_hint="Install ntn, the Notion CLI",
        login_hint="ntn login",
        brand="notion",
    ),
    Spec(
        "notion_docs",
        "Notion",
        "docs",
        description="Comment threads in the documentation that mention you or wait for your answer. Agents "
        "started by Charles get the documentation as context.",
        bucket="notion",
        rate_limit="150/m",
        config_keys=frozenset({"root_page_id", "root_page_title", "root_page_url"}),
        requirements=(Requirement(("root_page_id",), "Choose the root page of the documentation"),),
        workspace_keys=("root_page_title",),
        item_kinds=("notion_comment",),
        docs=DocsContext("root_page_title", "root_page_url", "Notion, readable with the ntn CLI"),
        cli="ntn",
        install_hint="Install ntn, the Notion CLI",
        login_hint="ntn login",
        brand="notion",
    ),
]

BY_KIND: dict[str, Spec] = {s.kind: s for s in CATALOG}


def register(spec: Spec, *item_kinds: ItemKind) -> Callable[[], None]:
    """Add a provider (and the item kinds only it reports) at runtime; returns the function that removes them.

    The catalog above is the list Charles ships; this is for tests and for embedding Charles with more providers.
    """
    CATALOG.append(spec)
    BY_KIND[spec.kind] = spec
    for kind in item_kinds:
        ITEM_KINDS[kind.key] = kind

    def unregister() -> None:
        CATALOG.remove(spec)
        BY_KIND.pop(spec.kind, None)
        for kind in item_kinds:
            ITEM_KINDS.pop(kind.key, None)

    return unregister


def item_kind(key: str) -> ItemKind:
    """The item kind ``key``; an unknown one (a provider that went away) is generic assigned work."""
    return ITEM_KINDS.get(key) or ItemKind(
        key, key.replace("_", " ").capitalize(), "Start session", 9, "assigned", "code"
    )


def bucket_of(kind: str) -> str:
    """The rate limit bucket of a provider kind (itself when it is not in the catalog)."""
    spec = BY_KIND.get(kind)
    return spec.bucket if spec else kind


def docs_specs() -> list[Spec]:
    """Providers that give agents documentation as context."""
    return [s for s in CATALOG if s.docs is not None]


def run_tools(kinds: Iterable[str]) -> tuple[str, ...]:
    """The permission rules agent runs need for the providers ``kinds``, once each, in catalog order."""
    wanted = set(kinds)
    return tuple(dict.fromkeys(t for s in CATALOG if s.kind in wanted for t in s.run_tools))
