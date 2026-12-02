"""Schedules events. ``ScheduleFired`` carries the whole run it asks for: ``tasks`` queues it."""

from dataclasses import dataclass
from dataclasses import field

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class ScheduleFired(Event):
    """The schedule's time came: queue this run (``tasks`` records it as failed when it cannot be queued).

    ``workspace_folders`` and ``docs_page`` (``(title, url, how to read it)``) are where the run may go and the
    documentation it points at, as read when the schedule fired. ``max_run_minutes``: how long the run may take
    before the runner closes it as failed (``None``: no limit).
    """

    schedule_id: int
    title: str
    prompt: str = field(repr=False)
    project_dir: str
    cli: str
    model: str | None
    effort: str | None
    allowed_tools: tuple[str, ...]
    agent_id: int
    prompt_id: int | None
    prompt_version: int | None
    workspace_folders: tuple[str, ...]
    docs_page: tuple[str, str, str] | None
    max_run_minutes: int | None = None
