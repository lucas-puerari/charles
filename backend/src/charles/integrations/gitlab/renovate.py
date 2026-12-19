"""What Renovate writes in its merge requests: the rebase checkbox, and the updates table.

Ticking the checkbox in the description makes Renovate recreate its branch on the target. The table says which
packages move from which version to which; a major one is not taken (Charles closes it, and Renovate then does not
propose that major again).
"""

import re

UNTICKED = "- [ ] <!-- rebase-check -->"
TICKED = "- [x] <!-- rebase-check -->"

# The change in a row of the updates table, wherever its column: `` `==1.2.3` → `==2.0.0` ``, also inside a link
# to the diff, and with ``->`` in older tables.
_CHANGE = re.compile(r"`(?P<old>[^`]+)`\s*(?:→|->)\s*`(?P<new>[^`]+)`")
# The major of a version, constraint or tag is its first number (``==1.2``, ``>=0.24,<0.25``, ``^9``, ``v3.7.0``,
# ``18-alpine``); a digest (``abc1234``, ``sha256:...``) has none, and is never read as a major.
_NUMBER = re.compile(r"\d+")
_DIGEST = re.compile(r"(sha\d*:)?[0-9a-f]{7,}")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def checkbox(description: object) -> str | None:
    """``"unticked"``, ``"ticked"`` (Renovate will recreate the branch at its next run), or ``None``: not Renovate's."""
    text = description if isinstance(description, str) else ""
    if UNTICKED in text:
        return "unticked"
    return "ticked" if TICKED in text else None


def tick(description: str) -> str:
    """The description with the checkbox ticked: that line only."""
    return description.replace(UNTICKED, TICKED, 1)


def major_update(description: object) -> str | None:
    """The first row of the updates table that changes a package's major, as ``"pkg 1.2.3 → 2.0.0"``; else ``None``.

    Major when the row's ``Update`` column says so, or when the first number of the version goes up (``0.17`` to
    ``0.18`` is not one). A row whose versions have no major (a digest) is never one.
    """
    text = description if isinstance(description, str) else ""
    for line in text.splitlines():
        change = _CHANGE.search(line) if line.startswith("|") else None
        if change is None:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        old, new = _major(change["old"]), _major(change["new"])
        if "major" in cells or (old is not None and new is not None and new > old):
            package = _LINK.sub(r"\1", cells[0]).split(" (")[0]
            return f"{package} {change['old']} → {change['new']}"
    return None


def _major(version: str) -> int | None:
    """The major of a version as Renovate writes it; ``None`` for a digest."""
    found = None if _DIGEST.fullmatch(version) else _NUMBER.search(version)
    return int(found[0]) if found is not None else None
