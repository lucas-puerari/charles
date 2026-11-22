"""What code hosts (GitHub, GitLab) share: the fast actions of a merge or pull request, and who is a dependency bot."""

from collections.abc import Mapping
import re
from typing import Any

# Merge request or pull request states (``payload["merge_status"]``, GitLab's vocabulary) that a merge can get
# past, after an approval for a dependency update.
MERGEABLE = frozenset({"mergeable", "not_approved"})


def code_review_actions(kind: str, payload: Mapping[str, Any], *, can_retry: bool) -> list[str]:
    """Fast actions on a merge or pull request, the same on every code host.

    Someone else's request: approve; a green dependency update: merge too. Your own ready request: merge.
    Your own, or a dependency update: rebase when behind without conflicts, retry failed checks (``can_retry``:
    the host gave what a retry needs).
    """
    out: list[str] = []
    bot = bool(payload.get("bot"))
    if kind == "review_requested":
        out.append("approve")
        mergeable = payload.get("merge_status") in MERGEABLE and not payload.get("conflicts")
        if bot and payload.get("ci") == "success" and mergeable:
            out.append("merge")  # a green dependency update: approve if needed, then merge
    if kind == "ready_to_merge":
        out.append("merge")
    # Your own request, or a dependency update: rebasing and re-running CI are yours to do. Not on someone else's.
    if kind != "review_requested" or bot:
        if payload.get("merge_status") == "need_rebase" and not payload.get("conflicts"):
            out.append("rebase")
        if payload.get("ci") == "failed" and can_retry:
            out.append("retry_pipeline")
    return out


# Who opens dependency updates unless the provider's ``bot_authors`` setting says otherwise.
DEFAULT_BOTS = ("renovate", "dependabot")


def is_bot(author: str, branch: str, bots: list[str] | tuple[str, ...], token_bot: re.Pattern[str]) -> bool:
    """Dependency bots, by author (one of ``bots`` or a token bot) or by a source branch named after one."""
    author, branch = author.lower(), branch.lower()
    return bool(token_bot.match(author)) or any(b in author or branch.startswith(f"{b}/") for b in bots)


def bot_names(config: Mapping[str, Any], default: tuple[str, ...]) -> list[str]:
    """The ``bot_authors`` setting (a list, or names separated by commas), else ``default``."""
    raw = config.get("bot_authors")
    names = raw.split(",") if isinstance(raw, str) else raw if isinstance(raw, list) else default
    return [str(n).strip().lower() for n in names if str(n).strip()]
