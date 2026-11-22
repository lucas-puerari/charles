"""Unchanged sentinel."""

from pydantic import BaseModel

from charles.core.types import Unchanged
from charles.core.types import UnchangedType


class Patch(BaseModel):
    name: str | UnchangedType | None = Unchanged


def test_unchanged_is_a_singleton_pydantic_accepts():
    assert UnchangedType() is Unchanged
    assert repr(Unchanged) == "Unchanged"
    assert Patch().name is Unchanged
    assert Patch(name=None).name is None
