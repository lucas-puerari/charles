"""Editor routes: pick the code editor (Preferences, Workspace), and open a local folder or file in it from the console.

Opening is the only way the console starts a program on this machine: the path must be absolute, exist and be
inside the home, and it is passed to the editor as one argument, never through a shell.
"""

from pathlib import Path

from fastapi import APIRouter
from fastapi import Response
from fastapi import status

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.integrations.editor import editors
from charles.interfaces.rest.editor.schemas.editor import EditorIn
from charles.interfaces.rest.editor.schemas.editor import EditorOut
from charles.interfaces.rest.editor.schemas.editor import EditorStatusOut
from charles.interfaces.rest.editor.schemas.editor import OpenIn
from charles.modules.workspace import views
from charles.modules.workspace.domain import folders
from charles.modules.workspace.domain.commands import SetEditor

router = APIRouter()


def _status(selected: str | None) -> EditorStatusOut:
    found = [editors.find(e) for e in editors.EDITORS]
    return EditorStatusOut(
        selected=selected,
        ready=any(f.editor.key == selected and f.argv is not None for f in found),
        editors=[
            EditorOut(key=f.editor.key, name=f.editor.name, cli=f.editor.cli, installed=f.argv is not None, path=f.via)
            for f in found
        ],
    )


def _selected(database: DatabaseDep) -> str | None:
    with database.session() as session:
        return views.editor(session)


@router.get("")
def get_editor(database: DatabaseDep) -> EditorStatusOut:
    """The editors Charles knows, which are installed, and the one picked."""
    return _status(_selected(database))


@router.put("")
def put_editor(body: EditorIn, bus: MessageBusDep, database: DatabaseDep) -> EditorStatusOut:
    """Pick the editor local folders open in, or none."""
    bus.handle(SetEditor(editor=body.editor, known=editors.KEYS))
    return _status(_selected(database))


def _local(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        raise DomainValidationError(f"Not an absolute path: {raw}")
    path = path.resolve()
    if not path.is_relative_to(folders.home()):
        raise DomainValidationError("Only folders and files inside your home open in the editor")
    if not path.exists():
        raise NotFoundError(f"{path} no longer exists")
    return path


@router.post("/open", status_code=status.HTTP_204_NO_CONTENT)
def open_in_editor(body: OpenIn, database: DatabaseDep) -> Response:
    """Open a local folder or file in the picked editor."""
    path = _local(body.path)
    key = _selected(database)
    editor = editors.by_key(key) if key is not None else None
    if editor is None:
        raise InvalidOperationError("No editor picked: choose one in Preferences, Workspace")
    try:
        editors.open_path(editors.find(editor), path)
    except OSError as exc:
        raise InvalidOperationError(f"{editor.name} cannot open it: {exc}") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
