"""Profile command handlers."""

from charles.core.registry import command_handler
from charles.modules.profile.domain.commands import SaveProfile
from charles.modules.profile.service.unit_of_work import ProfileUnitOfWork


@command_handler(SaveProfile)
def save_profile(cmd: SaveProfile, profile_uow: ProfileUnitOfWork) -> None:
    """Validate and store the profile."""
    with profile_uow:
        profile = profile_uow.repository.get()
        profile.change(name=cmd.name, language=cmd.language)
        profile_uow.repository.save(profile)
        profile_uow.commit()
