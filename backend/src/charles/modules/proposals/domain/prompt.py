"""The prompt of the run that acts on the user's answer to a proposal."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from charles.modules.proposals.domain.model import RUN
from charles.modules.proposals.domain.model import Proposal


@dataclass(frozen=True)
class ThreadWording:
    """How a provider's threads are named in a run's prompt, and the work that publishes an answer there."""

    noun: str
    work: str


GENERIC_THREAD = ThreadWording(
    "thread",
    "Do what the answer asks, with the rules you have for this work, then reply in the thread with what was "
    "decided and resolve it.\n",
)


def _history(row: Proposal) -> str:
    lines = [f"- {m['role']}: {m['text']}" for m in row.messages]
    return "\n".join(lines) or "- (none)"


def _option_line(index: int, option: Mapping[str, Any], recommended: int | None) -> str:
    detail = f": {option['detail']}" if option.get("detail") else ""
    return f"{index + 1}. {option['label']}{detail}{' (recommended)' if index == recommended else ''}"


def _instructions(row: Proposal, name: str, language: str, thread: ThreadWording) -> str:
    if row.kind != RUN:
        work, again = thread.work, f"`charles propose {row.url}`"
    else:
        work = "Do what the answer asks, continuing the work you were doing, with the rules you have for it.\n"
        again = "`charles propose` (no URL)"
    return (
        f"{work}"
        "Do exactly the option chosen, nothing more: no extra change it did not name.\n"
        f"Picking an option is {name}'s go-ahead for the work it names, even where your rules would not let you do "
        "it on your own (a new branch or merge request, in this repository or another, a commit, a reply): do it. "
        "It allows nothing the option does not name.\n"
        f'Once it is handled, run `charles proposal resolve {row.id} --summary "<what you did, one line>"`.\n'
        f"Never hand the same choice back. If you did your part and what is left belongs to someone else (a merge, "
        f'a release, a review), run `charles proposal wait {row.id} --on "<who must do what, with its link>"`: '
        f"it leaves {name}'s queue, and a later run finishes it once that happened. If something else stops you "
        f"(a tool, an access), say what and who can unblock it, and offer options that account for it with {again}. "
        f"Never write an option that hands {name} or anyone else work you can do yourself.\n"
        f"If the answer is a question, or you need more from {name} before acting, change nothing: end with "
        f"your reply in {language}, short (it is shown in Charles), and do not resolve. To offer new options "
        f"instead, run {again} again."
    )


def answer_prompt(  # ruff: ignore[too-many-parameters]
    row: Proposal, answer: str, *, name: str, language: str, resumed: bool, thread: ThreadWording = GENERIC_THREAD
) -> str:
    """What the run acting on ``answer`` is told; a resumed session already has the context.

    ``thread``: how the provider of a thread proposal names it and publishes the answer.
    """
    about = f" on {row.url}" if row.url else ""
    head = f'{name} answered your proposal {row.id}{about} ("{row.title}"):\n\n{answer}\n\n'
    if resumed:
        return head + _instructions(row, name, language, thread)
    options = "\n".join(_option_line(i, o, row.recommended) for i, o in enumerate(row.options))
    subject = f"{row.ref} in {row.project}" if row.kind == RUN else f"{thread.noun} {row.ref}"
    context = (
        f"Context: {subject}. You proposed this because: {row.reason}\n"
        f"Options:\n{options}\nConversation so far:\n{_history(row)}\n\n"
    )
    return head + context + _instructions(row, name, language, thread)
