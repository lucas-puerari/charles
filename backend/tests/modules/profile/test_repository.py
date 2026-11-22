"""Profile repository and views on the real schema."""

from charles.modules.profile import views
from charles.modules.profile.domain.model import Profile
from charles.modules.profile.service.unit_of_work import ProfileUnitOfWork


def test_defaults_then_insert_then_update(database):
    uow = ProfileUnitOfWork(database.session_factory)
    with database.session() as session:
        assert views.get_profile(session) == Profile()
    for name in ("Ada", "Grace"):
        with uow:
            profile = uow.repository.get()
            profile.change(name=name, language="Italian")
            uow.repository.save(profile)
            uow.commit()
        with database.session() as session:
            assert views.get_profile(session) == Profile(name, "Italian")


def test_without_commit_nothing_is_stored(database):
    uow = ProfileUnitOfWork(database.session_factory)
    with uow:
        profile = uow.repository.get()
        profile.change(name="Ada", language="English")
        uow.repository.save(profile)
    with database.session() as session:
        assert views.get_profile(session) == Profile()
