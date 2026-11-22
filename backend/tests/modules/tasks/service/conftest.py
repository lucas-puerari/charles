import pytest

from charles.modules.tasks.service import runner as runner_module
from tests.utils.runs import TERMINAL
from tests.utils.runs import ProcessTmux


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse] - every runner test needs a terminal to run in
def process_terminal(monkeypatch):
    """Runs start in a fake tmux of real processes (a test may fake tmux its own way on top of it)."""
    fake = ProcessTmux()
    for name in ("available", "start", "pane", "close"):
        monkeypatch.setattr(runner_module.tmux, name, getattr(fake, name))
    TERMINAL.append(fake)
    yield fake
    TERMINAL.remove(fake)
    for name in list(fake.processes):
        fake.close(name)
