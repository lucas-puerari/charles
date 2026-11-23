"""Dependency updates on autopilot: rebase and merge them without you, where the code host's provider allows it.

Opt-in per provider (``auto_merge_bots`` in its settings), GitLab only. Only merge requests waiting for your review
whose author is a trusted bot (an access-token user, or exactly one of the provider's ``bot_authors``) are touched,
each decided on GitLab's current state (``integrations.gitlab.autopilot``). At most one merge per project per round.
Every step is logged; a merged update leaves the inbox at the next sync.
"""

import logging
from typing import TYPE_CHECKING

from charles.core.clock import now
from charles.database.engine import Database
from charles.integrations import code_review
from charles.integrations import ratelimit
from charles.integrations.base import ProviderError
from charles.integrations.gitlab import autopilot
from charles.integrations.gitlab import client as gitlab
from charles.modules.inbox import views as inbox_views
from charles.modules.providers import views as provider_views

if TYPE_CHECKING:
    from datetime import datetime

log = logging.getLogger(__name__)

KIND = "gitlab"
SETTING = "auto_merge_bots"


def run_bot_autopilot(database: Database) -> list[tuple[str, autopilot.Step]]:
    """One round over the trusted bots' open updates; the ``(ref, step)`` it took. Nothing when it is off."""
    with database.session() as session:
        provider = provider_views.find_provider(session, KIND)
        if provider is None or not provider.is_active() or provider.config.get(SETTING) is not True:
            return []
        config = provider.runtime_config()
        bots = code_review.bot_names(config, code_review.DEFAULT_BOTS)
        refs = [
            str(item.payload.get("ref"))
            for item in inbox_views.open_items(session, now())
            if item.provider_id == provider.id
            and item.kind == "review_requested"
            and item.payload.get("bot") is True
            and gitlab.is_trusted_bot(str(item.payload.get("author") or ""), bots)
        ]
    host = str(config.get("host") or "gitlab.com")
    done: list[tuple[str, autopilot.Step]] = []
    merged: set[str] = set()
    # Oldest first in each project, once each (an update may have several open items).
    for ref in sorted(set(refs), key=_oldest_first):
        project = ref.rpartition("!")[0]
        try:
            with ratelimit.for_provider(KIND, paced=True):
                step = autopilot.advance(host, ref, may_merge=project not in merged)
        except ProviderError as exc:
            log.warning("bot autopilot: %s left as it is: %s", ref, exc.message)
            continue
        if step is None:
            continue
        log.info("bot autopilot: %s %s", step.value, ref)
        done.append((ref, step))
        if step is autopilot.Step.MERGED:
            merged.add(project)
    return done


def _oldest_first(ref: str) -> tuple[str, int]:
    """``group/project!12`` as ``("group/project", 12)``."""
    project, _, iid = ref.rpartition("!")
    return project, int(iid) if iid.isdigit() else 0


class BotAutopilot:
    """Runs a round after each GitLab sync: the inbox just learned which updates wait, nothing to do in between."""

    def __init__(self, database: Database) -> None:
        """Rounds over ``database``'s inbox."""
        self.database = database
        self.after: datetime | None = None

    def step(self) -> list[tuple[str, autopilot.Step]]:
        """A round when GitLab synced since the last one, else nothing."""
        with self.database.session() as session:
            provider = provider_views.find_provider(session, KIND)
            synced = provider.last_sync_at if provider is not None else None
        if synced is None or synced == self.after:
            return []
        self.after = synced
        return run_bot_autopilot(self.database)
