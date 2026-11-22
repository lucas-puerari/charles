"""The keys that pick an option in each agent CLI's TUI, and the options its screen shows.

Claude Code, opencode and pi number the options of a question or permission prompt and pick one on its digit
(checked on Claude Code 2.1: the digit picks at once, no Enter). A CLI's transcript does not have the question
while it waits (Claude Code writes it once answered), so the options are read from its screen.
"""

from dataclasses import dataclass
import re

MAX_CHOICE = 9


def choice_keys(cli: str, choice: int) -> list[str]:
    """Tmux key names that pick option ``choice`` (from 1) in ``cli``'s prompt; ``ValueError`` out of 1-9."""
    if not 1 <= choice <= MAX_CHOICE:
        raise ValueError(f"an option is picked by its number, 1 to {MAX_CHOICE}")
    _ = cli  # every supported TUI picks a numbered option on its digit
    return [str(choice)]


# "1. Red", "  2. Blue": an option line, after an optional cursor mark (U+276F, U+203A or ">").
_OPTION = re.compile(r"^\s*(?:[\u276f\u203a>]\s*)?(\d{1,2})\.\s+(\S.*?)\s*$")
# The lines of the screen's bottom where a prompt's options are.
SCREEN_TAIL = 30


@dataclass(frozen=True)
class ScreenOption:
    """An option the screen offers: its number (the key that picks it), label and the line under it, if any."""

    number: int
    label: str
    detail: str | None = None


def screen_options(screen: str) -> list[ScreenOption]:
    """The numbered options at the bottom of a TUI's screen, 1 to n in order; none when it shows no such list."""
    lines = [line for line in screen.rstrip().splitlines()[-SCREEN_TAIL:] if line.strip()]
    found: dict[int, ScreenOption] = {}
    for i, line in enumerate(lines):
        match = _OPTION.match(line)
        if match is None:
            continue
        number, label = int(match.group(1)), match.group(2)
        following = lines[i + 1] if i + 1 < len(lines) else ""
        indented = following.startswith("   ") and _OPTION.match(following) is None
        detail = following.strip() if indented and not set(following.strip()) <= {"\u2500", "-"} else None
        found[number] = ScreenOption(number=number, label=label, detail=detail)
    options = [found[n] for n in sorted(found)]
    return options if options and [o.number for o in options] == list(range(1, len(options) + 1)) else []
