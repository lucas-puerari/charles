"""Dependency updates on autopilot: close, rebase, fix and merge them without you, where the provider allows it.

Opt-in per provider (``auto_merge_bots`` in its settings), GitLab only. Only merge requests waiting for your review
whose author is a trusted bot (an access-token user, or exactly one of the provider's ``bot_authors``) are touched,
each decided on GitLab's current state (``integrations.gitlab.autopilot``). At most one merge per project per round.

A pipeline failed on an update's head queues a headless run that decides alone: retry an infrastructure failure,
wait for another update, close the update when it brings a breaking change, or fix it on its branch (Charles then
merges it once green). One run per head, at most ``MAX_FIX_RUNS`` per merge request, one at a time per project (the
updates of a project often depend on each other). Every step is logged; a closed or merged update leaves the inbox at
the next sync.
"""

from dataclasses import dataclass
from dataclasses import replace
import logging
from string import Template
from typing import TYPE_CHECKING

from charles.app.bootstrap import bootstrap
from charles.app.runs import queue_run_command
from charles.core.clock import now
from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import NotFoundError
from charles.database.engine import Database
from charles.integrations import code_review
from charles.integrations import ratelimit
from charles.integrations.base import ProviderError
from charles.integrations.git.repos import find_repos
from charles.integrations.git.repos import main_clone
from charles.integrations.gitlab import autopilot
from charles.integrations.gitlab import client as gitlab
from charles.modules.inbox import views as inbox_views
from charles.modules.providers import views as provider_views
from charles.modules.tasks import views as task_views
from charles.modules.workspace import views as workspace_views

if TYPE_CHECKING:
    from datetime import datetime

    from charles.modules.tasks.domain.model import Task

log = logging.getLogger(__name__)

KIND = "gitlab"
SETTING = "auto_merge_bots"
FIX_TITLE = "Fix or drop dependency update"
FIX_CLI = "claude"
# Runs per merge request: each fix pushes a new head, and an update its fixes never turn green must stop somewhere.
MAX_FIX_RUNS = 3
ACTIVE = frozenset({"queued", "running"})
SHA_SHOWN = 12

# What the run does. ``{{> Name}}`` are the shared blocks of Prompts, expanded when it is queued.
FIX_PROMPT = Template("""# Fix or drop a dependency update

Renovate's merge request $url ("$title") has a failed pipeline on its head `$sha`. Nobody reviews this run: you \
decide alone, and Charles merges on its own whatever turns green. `P` and `M` come from the URL.

{{> Shared: headless session}}

{{> Shared: GitLab and shell}}

{{> Shared: the MR branch}}

## Steps

1. Read `M` (`state`, `sha`, `source_branch`, `description`, `head_pipeline`). Not open, or `sha` is no longer
   `$sha`: stop, no change.
2. Read the failed jobs (`P/pipelines/<id>/jobs?scope[]=failed`) and the tail of each log (`P/jobs/<id>/trace`).
   Read the release notes or changelog of each updated package between the two versions (its repository or
   registry page; for our own libraries, their GitLab project: tags, merge requests, commits).
3. Decide one, in this order:
   - **Infrastructure** (runner, network, registry, a timeout unrelated to the update): retry each failed job once
     (`-X POST P/jobs/<id>/retry`), no commit. Jobs that already failed again after a retry are not infrastructure.
   - **Waiting for another update**: a version conflict with a dependency that another open Renovate merge request
     of the same project updates. No change: that one goes first.
   - **Breaking change**: the release notes declare one, or the update removes, renames or changes the behaviour of
     something our code uses, so our code (not only the lockfile or a test fixture) would have to change. The update
     is not taken: post a note on `M` (`-X POST M/notes`) saying which breaking change and where our code depends on
     it, with a link to the failing job, then close it (`-X PUT M -f state_event=close`). Renovate does not propose
     that version again.
   - **Already failing on the target branch**, not caused by the update: no change, report it.
   - **Otherwise**: fix it on the MR branch with the smallest change that makes the checks pass without changing what
     our code does (lockfile or constraints, a type annotation, a test fixture, formatting). Never disable or skip a
     check or a test.
4. A fix: checks and commit (below), then push (The MR branch). The pipeline restarts on its own.

{{> Shared: checks and commits}}

Commits on a dependency update have no task id: `fix(deps): <what> for <package> <version>`.

{{> Shared: text rules}}

## Final message

Italian, short: the decision (fixed, retried, waiting, closed, nothing), the cause, the commit or note link, the
checks run locally.""")


@dataclass(frozen=True)
class _Update:
    """A trusted bot's update waiting in the inbox, as the last sync saw it."""

    item_id: int
    ref: str
    url: str | None
    title: str
    head_sha: str

    @property
    def project(self) -> str:
        return self.ref.rpartition("!")[0]


def run_bot_autopilot(database: Database) -> list[tuple[str, autopilot.Step]]:
    """One round over the trusted bots' open updates; the ``(ref, step)`` it took. Nothing when it is off."""
    with database.session() as session:
        provider = provider_views.find_provider(session, KIND)
        if provider is None or not provider.is_active() or provider.config.get(SETTING) is not True:
            return []
        config = provider.runtime_config()
        bots = code_review.bot_names(config, code_review.DEFAULT_BOTS)
        updates = {
            str(item.payload.get("ref")): _Update(
                item.id,
                str(item.payload.get("ref")),
                item.url,
                item.title,
                str(item.payload.get("head_sha") or ""),
            )
            for item in inbox_views.open_items(session, now())
            if item.provider_id == provider.id
            and item.id is not None
            and item.kind == "review_requested"
            and item.payload.get("bot") is True
            and gitlab.is_trusted_bot(str(item.payload.get("author") or ""), bots)
        }
        fixes = {u.ref: _fix_runs(task_views.runs_for_item(session, u.item_id)) for u in updates.values()}
    host = str(config.get("host") or "gitlab.com")
    done: list[tuple[str, autopilot.Step]] = []
    merged: set[str] = set()
    fixing = {updates[ref].project for ref, runs in fixes.items() if any(r.status in ACTIVE for r in runs)}
    # Oldest first in each project, once each (an update may have several open items).
    for ref in sorted(updates, key=_oldest_first):
        update = updates[ref]
        try:
            with ratelimit.for_provider(KIND, paced=True):
                step = autopilot.advance(host, ref, may_merge=update.project not in merged)
        except ProviderError as exc:
            log.warning("bot autopilot: %s left as it is: %s", ref, exc.message)
            continue
        if step is autopilot.Step.FAILING:
            if update.project in fixing or not _may_fix(update, fixes[ref]) or not _queue_fix(database, update):
                continue
            fixing.add(update.project)
            step = autopilot.Step.FIX_QUEUED
        if step is None:
            continue
        log.info("bot autopilot: %s %s", step.value, ref)
        done.append((ref, step))
        if step is autopilot.Step.MERGED:
            merged.add(update.project)
    return done


def _fix_runs(runs: list["Task"]) -> list["Task"]:
    """The runs the autopilot queued to fix an update."""
    return [r for r in runs if r.title.startswith(FIX_TITLE)]


def _may_fix(update: _Update, runs: list["Task"]) -> bool:
    """No run on this head yet, none at work, fewer than ``MAX_FIX_RUNS``; a head the sync knows."""
    if not update.head_sha or len(runs) >= MAX_FIX_RUNS or any(r.status in ACTIVE for r in runs):
        return False
    return not any(update.head_sha[:SHA_SHOWN] in r.title for r in runs)


def _queue_fix(database: Database, update: _Update) -> bool:
    """Queue the run that fixes or drops ``update``, in its project's clone; whether it was queued.

    Not queued, and logged: no clone of the project in the workspace, a shared block of the prompt that does not
    expand, the CLI turned off.
    """
    with database.session() as session:
        clone = main_clone(find_repos(workspace_views.get_folders(session)), update.project)
        if clone is None:
            log.warning("bot autopilot: %s not fixed: no clone of %s in the workspace", update.ref, update.project)
            return False
        prompt = FIX_PROMPT.safe_substitute(url=update.url or update.ref, title=update.title, sha=update.head_sha)
        try:
            command = queue_run_command(
                session,
                title=f"{FIX_TITLE}: {update.ref} @ {update.head_sha[:SHA_SHOWN]}",
                prompt=prompt,
                project_dir=clone,
                cli=FIX_CLI,
                source_item_id=update.item_id,
            )
        except (DomainValidationError, NotFoundError) as exc:
            log.warning("bot autopilot: %s not fixed: %s", update.ref, exc.message)
            return False
    try:
        # Its prompt is built in: not the review prompt the item's kind would name.
        bootstrap(database).handle(replace(command, prompt_id=None, prompt_version=None))
    except (DomainValidationError, NotFoundError) as exc:
        log.warning("bot autopilot: %s not fixed: %s", update.ref, exc.message)
        return False
    return True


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
