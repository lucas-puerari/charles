"""Prompts that include other prompts: ``{{> Name}}`` stands for the whole text of the prompt called ``Name``.

Shared rules (the shell, GitLab access, text rules, the review procedure) are written once, in a prompt of their
own, and included where they apply. Includes nest (an included prompt may include others) up to ``MAX_DEPTH``.
They are expanded when a run is queued, so a run always gets plain text, and checked when a prompt is saved.
"""

from collections.abc import Callable
import re

from charles.core.exceptions import DomainValidationError

INCLUDE = re.compile(r"\{\{>\s*([^{}]+?)\s*\}\}")
# ``{{url}}`` and co.: the console fills them in the prompt a session starts from, before the includes are expanded.
ITEM_FIELD = re.compile(r"\{\{\s*\w+\s*\}\}")
MAX_DEPTH = 5


def included(body: str) -> list[str]:
    """The names ``body`` includes directly, in order, once each."""
    return list(dict.fromkeys(INCLUDE.findall(body)))


def expand(body: str, body_of: Callable[[str], str | None], *, _chain: tuple[str, ...] = ()) -> str:
    """``body`` with every ``{{> Name}}`` replaced by that prompt's expanded text (``body_of``: by name).

    Raises:
        DomainValidationError: An unknown prompt, a prompt that includes itself, more than ``MAX_DEPTH`` levels,
            or an included prompt with item fields (``{{url}}``: nothing would fill them).
    """
    if len(_chain) > MAX_DEPTH:
        raise DomainValidationError(f"Includes nest more than {MAX_DEPTH} levels: {' > '.join(_chain)}")

    def one(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in _chain:
            raise DomainValidationError(f"{' > '.join((*_chain, name))}: a prompt cannot include itself")
        text = body_of(name)
        if text is None:
            raise DomainValidationError(f"{{{{> {name}}}}}: no prompt is called {name!r}")
        if ITEM_FIELD.search(INCLUDE.sub("", text)):
            raise DomainValidationError(
                f"{name!r} uses item fields such as {{{{url}}}}: only the prompt a session starts from can"
            )
        return expand(text, body_of, _chain=(*_chain, name)).strip()

    return INCLUDE.sub(one, body)
