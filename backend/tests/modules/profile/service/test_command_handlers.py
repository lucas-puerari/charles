"""SaveProfile handler, with an in-memory repository."""

import pytest

from charles.core.exceptions import DomainValidationError
from charles.modules.profile.domain.commands import SaveProfile
from charles.modules.profile.domain.events import ProfileSaved
from charles.modules.profile.domain.model import Profile
from charles.modules.profile.service.handlers.command_handlers import save_profile
from tests.utils.fakes import FakeUnitOfWork


class InMemoryProfiles:
    def __init__(self) -> None:
        self.seen: dict[int, Profile] = {}
        self.stored: Profile | None = None

    def get(self) -> Profile:
        profile = Profile() if self.stored is None else Profile(self.stored.name, self.stored.language)
        self.seen[id(profile)] = profile
        return profile

    def save(self, profile: Profile) -> None:
        self.stored = profile


def test_saves_and_raises_the_event():
    uow = FakeUnitOfWork(InMemoryProfiles())
    save_profile(SaveProfile(name="Ada", language="English"), uow)
    assert uow.repository.stored == Profile("Ada", "English")
    assert uow.committed == 1
    assert uow.collect_new_events() == [ProfileSaved(name="Ada", language="English")]


def test_invalid_input_saves_nothing():
    uow = FakeUnitOfWork(InMemoryProfiles())
    with pytest.raises(DomainValidationError):
        save_profile(SaveProfile(name="", language="English"), uow)
    assert (uow.repository.stored, uow.committed) == (None, 0)
