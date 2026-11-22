"""Profile routes: read and save."""

from fastapi import APIRouter

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.interfaces.rest.profile.schemas.profile import ProfileBody
from charles.modules.profile import views
from charles.modules.profile.domain.commands import SaveProfile

router = APIRouter()


@router.get("")
def get_profile(database: DatabaseDep) -> ProfileBody:
    """The profile, with defaults for what is not set."""
    with database.session() as session:
        return ProfileBody.model_validate(views.get_profile(session))


@router.put("")
def put_profile(body: ProfileBody, bus: MessageBusDep, database: DatabaseDep) -> ProfileBody:
    """Save the profile; agents use it from their next answer."""
    bus.handle(SaveProfile(name=body.name, language=body.language))
    with database.session() as session:
        return ProfileBody.model_validate(views.get_profile(session))
