"""Renovate's rebase checkbox in a merge request description."""

from charles.integrations.gitlab import renovate

ASK = " - [ ] <!-- rebase-check -->If you want to rebase/retry this MR, check this box\n - [ ] other"


def test_reads_the_checkbox():
    assert renovate.checkbox(ASK) == "unticked"
    assert renovate.checkbox(renovate.tick(ASK)) == "ticked"
    assert renovate.checkbox("A human's MR") is None
    assert renovate.checkbox(None) is None


def test_ticks_that_line_only():
    assert (
        renovate.tick(ASK)
        == " - [x] <!-- rebase-check -->If you want to rebase/retry this MR, check this box\n - [ ] other"
    )
