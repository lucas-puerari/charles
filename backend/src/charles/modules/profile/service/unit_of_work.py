"""Profile unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.profile.domain.model import Profile
from charles.modules.profile.repository import ProfileRepository


class ProfileUnitOfWork(GenericSqlAlchemyUnitOfWork[Profile, ProfileRepository]):
    """A transaction over the profile."""

    repository_class = ProfileRepository
