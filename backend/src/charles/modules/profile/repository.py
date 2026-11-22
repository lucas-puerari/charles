"""Profile repository: the aggregate kept as one JSON value in the ``setting`` key/value table."""

from typing import Any

from sqlalchemy import insert
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.orm import Session

from charles.core.repository import BaseRepository
from charles.database.orm.tables.setting import setting_table
from charles.modules.profile.domain.model import DEFAULT_LANGUAGE
from charles.modules.profile.domain.model import DEFAULT_NAME
from charles.modules.profile.domain.model import Profile


def load(session: Session) -> Profile:
    """The stored profile, with the defaults for what is not set (not tracked: for reads)."""
    value: dict[str, Any] = (
        session.scalar(select(setting_table.c.value).where(setting_table.c.key == Profile.key)) or {}
    )
    return Profile(name=value.get("name") or DEFAULT_NAME, language=value.get("language") or DEFAULT_LANGUAGE)


class ProfileRepository(BaseRepository[Profile]):
    """Load and store the one profile."""

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def get(self) -> Profile:
        """The profile (defaults when never saved), tracked for its events."""
        return self._track(load(self.session))

    def save(self, profile: Profile) -> None:
        """Write the profile's values to its row, creating it the first time."""
        value = {"name": profile.name, "language": profile.language}
        exists = self.session.scalar(select(setting_table.c.key).where(setting_table.c.key == Profile.key))
        if exists is None:
            self.session.execute(insert(setting_table).values(key=Profile.key, value=value))
        else:
            self.session.execute(update(setting_table).where(setting_table.c.key == Profile.key).values(value=value))
        self._track(profile)
