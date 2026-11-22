"""Profile schemas."""

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from charles.modules.profile.domain.model import LANGUAGE_MAX
from charles.modules.profile.domain.model import NAME_MAX


class ProfileBody(BaseModel):
    """How agents refer to the user, and the language of the replies shown in Charles."""

    model_config = ConfigDict(from_attributes=True)

    name: str = Field(min_length=1, max_length=NAME_MAX)
    language: str = Field(min_length=1, max_length=LANGUAGE_MAX)
