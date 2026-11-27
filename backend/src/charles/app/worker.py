"""Background loops of the platform."""

from collections.abc import Callable
from functools import partial
import logging
import threading

from charles.app.bootstrap import bootstrap
from charles.app.bots import BotAutopilot
from charles.app.runs import RunSessionProbe
from charles.app.runs import enabled_clis
from charles.app.schedules import run_due_schedules
from charles.app.settings import Settings
from charles.app.sync import refresh_stale_status
from charles.app.sync import sync_due
from charles.core.clock import now
from charles.database.engine import Database
from charles.integrations.agent_cli import context
from charles.integrations.base import Detector
from charles.integrations.base import Factory
from charles.integrations.tmux import client as tmux
from charles.modules.proposals.domain.commands import SettleProposals
from charles.modules.sessions.domain.commands import MarkLive
from charles.modules.sessions.service import upkeep
from charles.modules.sessions.service.ingest import claude_code
from charles.modules.sessions.service.ingest import claude_registry
from charles.modules.sessions.service.ingest import codex
from charles.modules.sessions.service.ingest import opencode
from charles.modules.sessions.service.ingest import pi
from charles.modules.tasks.service.runner import Runner

log = logging.getLogger(__name__)


def _each(name: str, step: Callable[[], object]) -> None:
    """Run one worker sub-step without blocking the rest of the tick on failure."""
    try:
        step()
    except Exception:
        log.exception("%s step failed", name)


class Loop(threading.Thread):
    """Run ``step`` every ``interval`` seconds until stopped; errors never kill it."""

    def __init__(self, name: str, interval: float, step: Callable[[], object], stop: threading.Event) -> None:
        """Configure the loop."""
        super().__init__(name=f"charles-{name}", daemon=True)
        self.interval, self.step, self.stop_event = interval, step, stop

    def run(self) -> None:
        """Loop body."""
        while not self.stop_event.is_set():
            try:
                self.step()
            except Exception:
                log.exception("%s step failed", self.name)
            self.stop_event.wait(self.interval)


class Worker:
    """Owns the live loop (who is online, task runner), the scan loop (transcripts) and the provider loop."""

    def __init__(self, settings: Settings, database: Database, factory: Factory, detector: Detector) -> None:
        """Wire loops to settings, database and provider clients."""
        self.stop_event = threading.Event()
        self.settings, self.database = settings, database
        self.factory, self.detector = factory, detector
        self.runner = Runner(
            database,
            lambda deps: bootstrap(database, dependencies=deps),
            limit=settings.max_concurrent_runs,
            probe=RunSessionProbe(database, settings.opencode_db),
            clis=lambda: enabled_clis(database),
        )
        self.bots = BotAutopilot(database)
        self.loops = [
            Loop("live", settings.live_interval_s, self.fast_step, self.stop_event),
            Loop("scan", settings.scan_interval_s, self.slow_step, self.stop_event),
            Loop("providers", settings.provider_check_s, self.provider_step, self.stop_event),
        ]

    def provider_step(self) -> None:
        """Re-check provider CLIs when stale, poll the providers that are due, then the rest of the round.

        After a GitLab sync, dependency updates move on (when turned on); settled decisions close.
        """
        bus = bootstrap(self.database)
        _each("refresh stale status", lambda: refresh_stale_status(self.database, bus, self.detector))
        _each("sync due", lambda: sync_due(self.database, bus, self.factory))
        _each("bot autopilot", self.bots.step)
        _each("settle proposals", lambda: bus.handle(SettleProposals()))

    def fast_step(self) -> None:
        """Refresh which sessions are online (claude registry, pi, opencode and codex processes), run due schedules.

        Charles' terminals are listed once per step: a session whose process runs in one can be typed into.
        A disabled CLI is not looked at: its sessions are all offline.
        """
        bus = bootstrap(self.database)
        terminals, enabled = tmux.live_targets(), enabled_clis(self.database)
        live: dict[str, Callable[[], object]] = {
            "claude": lambda: claude_registry.scan(self.settings.claude_dir, bus, terminals),
            "pi": lambda: pi.scan_live(self.settings.pi_dir, bus, terminals=terminals),
            "opencode": lambda: opencode.scan_live(self.settings.opencode_db, bus, terminals=terminals),
            "codex": lambda: codex.scan_live(self.settings.codex_dir, bus, terminals=terminals),
        }
        for cli, scan in live.items():
            if cli in enabled:
                _each(f"{cli} live", scan)
            else:
                _each(f"{cli} offline", partial(bus.handle, MarkLive(cli=cli, live=())))
        _each("schedules", lambda: run_due_schedules(self.database, bus))
        _each("runner", self.runner.step)

    def slow_step(self) -> None:
        """Incremental read of the enabled agents' transcripts (claude, opencode, pi, codex) for usage and history."""
        bus, enabled = bootstrap(self.database), enabled_clis(self.database)
        # claude and codex record no cost: the catalogs' prices give it.
        prices = context.prices(self.settings.model_catalogs)
        scans: dict[str, Callable[[], object]] = {
            "claude": lambda: claude_code.scan(self.database, self.settings.claude_dir, bus, prices),
            "opencode": lambda: opencode.scan(
                self.database, self.settings.opencode_db, bus, retention_days=self.settings.transcript_retention_days
            ),
            "pi": lambda: pi.scan(self.database, self.settings.pi_dir, bus),
            "codex": lambda: codex.scan(self.database, self.settings.codex_dir, bus, prices),
        }
        # Before the scans: the backfill copies what they read before the archive existed.
        retention = self.settings.transcript_retention_days
        _each("transcripts", lambda: upkeep.step(self.database, bus, enabled, retention, now()))
        for cli, scan in scans.items():
            if cli in enabled:
                _each(cli, scan)

    def start(self) -> None:
        """Start all loops (after failing tasks orphaned by a previous run)."""
        self.runner.reconcile_orphans()
        for loop in self.loops:
            loop.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Signal loops and wait for them."""
        self.stop_event.set()
        for loop in self.loops:
            loop.join(timeout)
