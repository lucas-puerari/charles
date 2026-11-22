"""Tasks commands keep prompts and agent output out of logs."""

from charles.modules.tasks.domain.commands import FinishRun
from charles.modules.tasks.domain.commands import QueueRun
from charles.modules.tasks.domain.model import RunContext


def test_prompts_and_output_are_not_in_repr():
    queued = repr(QueueRun(title="Fix", prompt="secret prompt", project_dir="/w", cli="claude", context=RunContext(())))
    assert "secret prompt" not in queued
    assert "title='Fix'" in queued
    finished = repr(FinishRun(run_id=3, exit_code=0, output="secret output"))
    assert "secret output" not in finished
    assert "run_id=3" in finished
