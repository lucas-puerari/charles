"""Renovate's rebase checkbox: ticking it in the description makes Renovate recreate its branch on the target."""

UNTICKED = "- [ ] <!-- rebase-check -->"
TICKED = "- [x] <!-- rebase-check -->"


def checkbox(description: object) -> str | None:
    """``"unticked"``, ``"ticked"`` (Renovate will recreate the branch at its next run), or ``None``: not Renovate's."""
    text = description if isinstance(description, str) else ""
    if UNTICKED in text:
        return "unticked"
    return "ticked" if TICKED in text else None


def tick(description: str) -> str:
    """The description with the checkbox ticked: that line only."""
    return description.replace(UNTICKED, TICKED, 1)
