"""Editor schemas: the editors as Settings shows them, the pick, and a path to open."""

from pydantic import BaseModel
from pydantic import Field


class EditorOut(BaseModel):
    """An editor Charles knows; ``path``: its command or macOS app, when installed."""

    key: str
    name: str
    cli: str
    installed: bool
    path: str | None


class EditorStatusOut(BaseModel):
    """The editors, the one picked (``None``: none) and ``ready``: picked and installed, so paths open in it."""

    selected: str | None
    ready: bool
    editors: list[EditorOut]


class EditorIn(BaseModel):
    """The editor to pick, or ``None`` for none."""

    editor: str | None


class OpenIn(BaseModel):
    """An absolute path of a folder or file inside the home."""

    path: str = Field(min_length=1, max_length=4096)
