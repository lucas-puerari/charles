"""SetFolders handler, with an in-memory repository and a fake home."""

import pytest

from charles.core.exceptions import DomainValidationError
from charles.modules.workspace.domain.commands import SetEditor
from charles.modules.workspace.domain.commands import SetFolders
from charles.modules.workspace.domain.events import EditorSet
from charles.modules.workspace.domain.events import FoldersSet
from charles.modules.workspace.domain.model import Workspace
from charles.modules.workspace.service.handlers.command_handlers import set_editor
from charles.modules.workspace.service.handlers.command_handlers import set_folders
from tests.utils.fakes import FakeUnitOfWork
from tests.utils.repos import fake_home


@pytest.fixture
def home(tmp_path, monkeypatch):
    return fake_home(tmp_path, monkeypatch)


class InMemoryWorkspaces:
    def __init__(self) -> None:
        self.seen: dict[int, Workspace] = {}
        self.stored: Workspace | None = None

    def get(self) -> Workspace:
        workspace = Workspace() if self.stored is None else Workspace(self.stored.folders)
        self.seen[id(workspace)] = workspace
        return workspace

    def save(self, workspace: Workspace) -> None:
        self.stored = workspace


def test_validates_on_disk_then_saves_and_raises_the_event(home):
    (home / "a" / "b").mkdir(parents=True)
    (home / "c").mkdir()
    uow = FakeUnitOfWork(InMemoryWorkspaces())
    set_folders(SetFolders(folders=(f" {home / 'a' / 'b'} ", str(home / "a"), str(home / "c"))), uow)
    expected = [str(home / "a"), str(home / "c")]
    assert uow.repository.stored == Workspace(expected)
    assert uow.committed == 1
    assert uow.collect_new_events() == [FoldersSet(folders=tuple(expected))]


@pytest.mark.parametrize(("folder", "message"), [("/", "inside your home"), ("nope", "Not a folder")])
def test_invalid_folder_saves_nothing(home, folder, message):
    (home / "c").mkdir()
    raw = folder if folder == "/" else str(home / folder)
    uow = FakeUnitOfWork(InMemoryWorkspaces())
    with pytest.raises(DomainValidationError, match=message):
        set_folders(SetFolders(folders=(str(home / "c"), raw)), uow)
    assert (uow.repository.stored, uow.committed) == (None, 0)


def test_set_editor_saves_and_raises_the_event():
    uow = FakeUnitOfWork(InMemoryWorkspaces())
    set_editor(SetEditor(editor="cursor", known=frozenset({"cursor"})), uow)
    assert uow.repository.stored == Workspace(editor="cursor")
    assert uow.committed == 1
    assert uow.collect_new_events() == [EditorSet(editor="cursor")]
