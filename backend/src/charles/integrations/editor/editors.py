"""The code editors Charles can open a local folder or file in (Preferences, Workspace).

An editor is found by its command on the PATH or, on macOS, by its app: an editor installed without its command
(VS Code's ``code`` is often only a shell alias) still opens with ``open -a``.
"""

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys


@dataclass(frozen=True)
class Editor:
    """An editor Charles knows: its key in Preferences, its name, its command and its macOS app."""

    key: str
    name: str
    cli: str
    app: str


EDITORS: tuple[Editor, ...] = (
    Editor("vscode", "VS Code", "code", "Visual Studio Code"),
    Editor("cursor", "Cursor", "cursor", "Cursor"),
    Editor("zed", "Zed", "zed", "Zed"),
)
KEYS = frozenset(e.key for e in EDITORS)


def app_dirs() -> tuple[Path, ...]:
    """Where macOS apps are installed."""
    return (Path("/Applications"), Path.home() / "Applications")


@dataclass(frozen=True)
class Found:
    """An editor on this machine: ``argv`` opens a path when followed by it, ``via`` is what was found.

    Both ``None``: not installed.
    """

    editor: Editor
    argv: tuple[str, ...] | None
    via: str | None


def find(editor: Editor) -> Found:
    """The editor's command on the PATH, else its macOS app, else not installed."""
    cli = shutil.which(editor.cli)
    if cli is not None:
        return Found(editor, (cli,), cli)
    if sys.platform == "darwin":
        for folder in app_dirs():
            app = folder / f"{editor.app}.app"
            if app.is_dir():
                return Found(editor, ("open", "-a", str(app)), str(app))
    return Found(editor, None, None)


def by_key(key: str) -> Editor | None:
    """The editor with ``key``, or ``None``."""
    return next((e for e in EDITORS if e.key == key), None)


def open_path(found: Found, path: Path) -> None:
    """Open ``path`` (absolute, so never read as a flag) in the editor, without waiting for it.

    Raises:
        FileNotFoundError: The editor is not installed (its command failing to start raises ``OSError`` too).
    """
    if found.argv is None:
        raise FileNotFoundError(f"{found.editor.name} is not installed")
    subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - an argv, never a shell
        [*found.argv, str(path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
