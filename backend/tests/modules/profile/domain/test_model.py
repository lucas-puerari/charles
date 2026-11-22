"""Profile aggregate: validation and the event of a change."""

import pytest

from charles.core.exceptions import DomainValidationError
from charles.modules.profile.domain.events import ProfileSaved
from charles.modules.profile.domain.model import Profile


def test_defaults_and_value_equality():
    assert Profile() == Profile("the user", "English")
    assert Profile("Ada", "English") != Profile("Ada", "Italian")
    assert Profile() != "the user"
    assert len({Profile(), Profile()}) == 1
    assert repr(Profile()) == "<Profile profile>"


def test_change_cleans_the_values_and_records_the_event():
    profile = Profile()
    profile.change(name="  Lucas  P. ", language="Italian")
    assert (profile.name, profile.language) == ("Lucas P.", "Italian")  # line breaks and runs of spaces collapse
    assert profile.events == [ProfileSaved(name="Lucas P.", language="Italian")]


@pytest.mark.parametrize(
    ("name", "language"),
    [("", "English"), ("a `rm` b", "English"), ("Lucas", "It4lian"), ("x" * 81, "English")],
)
def test_change_refuses_what_cannot_go_into_a_prompt(name, language):
    profile = Profile()
    with pytest.raises(DomainValidationError, match="on one line"):
        profile.change(name=name, language=language)
    assert profile == Profile()
    assert profile.events == []
