"""Profile aggregate: who the agents work for, and the language of the replies they leave in Charles."""

import re
from typing import ClassVar

from charles.core.exceptions import DomainValidationError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.modules.profile.domain.events import ProfileSaved

NAME_MAX, LANGUAGE_MAX = 80, 40
DEFAULT_NAME, DEFAULT_LANGUAGE = "the user", "English"
# One line each: both go into agent prompts as plain words.
_NAME = re.compile(r"^[^\r\n\t`\"]+$")
_LANGUAGE = re.compile(r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ \-()]*$")


def _clean(raw: str, *, field: str, limit: int, pattern: re.Pattern[str]) -> str:
    """The value on one line, spaces collapsed.

    Raises:
        DomainValidationError: Empty, too long, or with characters the field does not take.
    """
    value = " ".join(raw.split())
    if not value or len(value) > limit or pattern.match(value) is None:
        raise DomainValidationError(f"Give a {field} on one line, up to {limit} characters")
    return value


class Profile(BaseAggregateRoot):
    """``name``: how agents refer to the user. ``language``: the language of the replies shown in Charles.

    There is one profile: its identity is its key in the ``setting`` table.
    """

    _id_field: ClassVar[str] = "key"
    key: ClassVar[str] = "profile"

    def __init__(self, name: str = DEFAULT_NAME, language: str = DEFAULT_LANGUAGE) -> None:
        """A profile as stored (or the defaults); use :meth:`change` for input to validate."""
        super().__init__()
        self.name = name
        self.language = language

    def change(self, *, name: str, language: str) -> None:
        """Set both, validated (see ``_clean``), and record :class:`ProfileSaved`; nothing changes on an error."""
        clean_name = _clean(name, field="name", limit=NAME_MAX, pattern=_NAME)
        clean_language = _clean(language, field="language", limit=LANGUAGE_MAX, pattern=_LANGUAGE)
        self.name, self.language = clean_name, clean_language
        self.events.append(ProfileSaved(name=self.name, language=self.language))

    def __eq__(self, other: object) -> bool:
        """Profiles are values: equal when name and language are."""
        return isinstance(other, Profile) and (self.name, self.language) == (other.name, other.language)

    def __hash__(self) -> int:
        """Hash of name and language."""
        return hash((self.name, self.language))
