"""Profile read side."""

from sqlalchemy.orm import Session

from charles.modules.profile.domain.model import Profile
from charles.modules.profile.repository import load


def get_profile(session: Session) -> Profile:
    """The profile, with defaults for what is not set."""
    return load(session)
