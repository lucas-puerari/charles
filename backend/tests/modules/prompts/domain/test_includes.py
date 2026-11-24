"""``{{> Name}}``: one prompt's text inside another, nested, checked."""

import pytest

from charles.core.exceptions import DomainValidationError
from charles.modules.prompts.domain.includes import MAX_DEPTH
from charles.modules.prompts.domain.includes import expand
from charles.modules.prompts.domain.includes import included

PROMPTS = {
    "Shell": "zsh on macOS.\n",
    "GitLab": "Use glab.\n{{> Shell}}",
    "Loop": "{{>Loop}}",
    "Item": "Review {{url}}",
}


def test_lists_what_a_prompt_includes_once_in_order():
    assert included("{{> GitLab}} then {{>Shell}} and {{> GitLab }}") == ["GitLab", "Shell"]
    assert included("Review {{url}}") == []


def test_expands_nested_includes_and_leaves_item_fields_of_the_prompt_itself():
    text = "Review {{url}}.\n\n{{> GitLab}}\n\nDone."
    assert expand(text, PROMPTS.get) == "Review {{url}}.\n\nUse glab.\nzsh on macOS.\n\nDone."


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{{> Nope}}", "no prompt is called 'Nope'"),
        ("{{> Loop}}", "Loop > Loop: a prompt cannot include itself"),
        ("{{> Item}}", "'Item' uses item fields"),
    ],
)
def test_refuses_what_cannot_expand(text, message):
    with pytest.raises(DomainValidationError, match=message):
        expand(text, PROMPTS.get)


def test_refuses_includes_nested_too_deep():
    chain = {f"P{i}": f"{{{{> P{i + 1}}}}}" for i in range(MAX_DEPTH + 2)} | {f"P{MAX_DEPTH + 2}": "end"}
    with pytest.raises(DomainValidationError, match=f"more than {MAX_DEPTH} levels"):
        expand("{{> P0}}", chain.get)
