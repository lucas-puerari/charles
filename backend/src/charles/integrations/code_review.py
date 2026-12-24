"""What code hosts (GitHub, GitLab) share: the fast actions of a merge or pull request, and who is a dependency bot."""

from collections.abc import Mapping
import re
from typing import Any

# Merge request or pull request states (``payload["merge_status"]``, GitLab's vocabulary) that a merge can get
# past, after an approval for a dependency update.
MERGEABLE = frozenset({"mergeable", "not_approved"})


def answer_work(noun: str, short: str) -> str:
    """What a run acting on an answer to a proposal on a merge or pull request thread does.

    ``noun``: the request's name, ``short``: its abbreviation. Its own change goes on the request's branch. A change
    outside it (in another repository, or a separate request in the same one, such as a library to publish first),
    which the review rules make a proposal of, goes in a request of its own: without that sentence the run had no
    rule allowing it and handed the answer back, six times on one proposal when the change was in the same
    repository.
    """
    return (
        f"Do what the answer asks, with the rules you have for this {noun}: put the worktree on the {short} "
        "head, change the code, run the checks, commit, push, then reply in the thread "
        "(`Fixed in <short sha>: ...`) and resolve it.\n"
        f"If the option chosen is a change outside this {noun} (in another repository, or a separate {noun} in "
        "this one), the answer allows it: make it on a new branch in a worktree of that repository's clone, and "
        f"open its own {noun} as your rules for opening one say; push nothing to this {noun}. Then reply in the "
        "thread with its link and what it changes, and resolve the thread.\n"
        "If the answer needs no change (keep it as is, accept a limit, a decision for later), reply in the thread "
        "with what was decided, in one or two sentences, and resolve it unless the thread still asks for more: "
        "the next run and the reviewer read the thread, not Charles.\n"
    )


def _is_behind(payload: Mapping[str, Any]) -> bool:
    """The source branch lacks commits of the target: the host says so, or counts them."""
    behind = payload.get("behind")
    return payload.get("merge_status") == "need_rebase" or (type(behind) is int and behind > 0)


def code_review_actions(kind: str, payload: Mapping[str, Any], *, can_retry: bool) -> list[str]:
    """Fast actions on a merge or pull request, the same on every code host.

    Someone else's request: approve (unless you already did); a green dependency update: merge too.
    Your own ready request: merge.
    Your own, or a dependency update: rebase when behind without conflicts, retry failed checks (``can_retry``:
    the host gave what a retry needs).

    Behind is ``need_rebase`` or a positive ``behind`` count: GitLab computes the merge status lazily, so after
    the target moves it reports ``unchecked`` or ``checking`` for a while, while the commit count is already right.
    """
    out: list[str] = []
    bot = bool(payload.get("bot"))
    if kind == "review_requested":
        if not payload.get("you_approved"):
            out.append("approve")
        mergeable = payload.get("merge_status") in MERGEABLE and not payload.get("conflicts")
        if bot and payload.get("ci") == "success" and mergeable:
            out.append("merge")  # a green dependency update: approve if needed, then merge
    if kind == "ready_to_merge":
        out.append("merge")
    # Your own request, or a dependency update: rebasing and re-running CI are yours to do. Not on someone else's.
    if kind != "review_requested" or bot:
        if _is_behind(payload) and not payload.get("conflicts"):
            out.append("rebase")
        if payload.get("ci") == "failed" and can_retry:
            out.append("retry_pipeline")
        # Conflicts on a Renovate update: Renovate recreates its branch when asked (its rebase checkbox).
        if bot and payload.get("conflicts") and payload.get("renovate_rebase") == "unticked":
            out.append("recreate")
    return out


# Who opens dependency updates unless the provider's ``bot_authors`` setting says otherwise.
DEFAULT_BOTS = ("renovate", "dependabot")


def is_bot(author: str, branch: str, bots: list[str] | tuple[str, ...], token_bot: re.Pattern[str]) -> bool:
    """Dependency bots, by author (one of ``bots`` or a token bot) or by a source branch named after one."""
    author, branch = author.lower(), branch.lower()
    return bool(token_bot.match(author)) or any(b in author or branch.startswith(f"{b}/") for b in bots)


def is_trusted_bot(author: str, bots: list[str] | tuple[str, ...], token_bot: re.Pattern[str]) -> bool:
    """A bot Charles may act for on its own: an access-token user, or exactly one of ``bots``.

    Stricter than :func:`is_bot`: a branch named ``renovate/...`` or an author that only contains a bot's name
    can be anyone's, and a merge made on their behalf would carry the user's name.
    """
    author = author.lower()
    return bool(token_bot.match(author)) or author in bots


def bot_names(config: Mapping[str, Any], default: tuple[str, ...]) -> list[str]:
    """The ``bot_authors`` setting (a list, or names separated by commas), else ``default``."""
    raw = config.get("bot_authors")
    names = raw.split(",") if isinstance(raw, str) else raw if isinstance(raw, list) else default
    return [str(n).strip().lower() for n in names if str(n).strip()]
