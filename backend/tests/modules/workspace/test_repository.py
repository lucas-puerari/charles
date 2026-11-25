"""Workspace repository and views on the real schema."""

from pathlib import Path

from charles.modules.workspace import views
from charles.modules.workspace.service.unit_of_work import WorkspaceUnitOfWork


def test_empty_then_insert_then_update(database, tmp_path):
    uow = WorkspaceUnitOfWork(database.session_factory)
    with database.session() as session:
        assert views.get_folders(session) == []
    for folders in ([tmp_path / "b", tmp_path / "a"], [tmp_path / "c"]):
        with uow:
            workspace = uow.repository.get()
            workspace.set_folders(folders)
            uow.repository.save(workspace)
            uow.commit()
        with database.session() as session:
            assert views.get_folders(session) == [str(p) for p in folders]  # stored in the order given


def test_without_commit_nothing_is_stored(database):
    uow = WorkspaceUnitOfWork(database.session_factory)
    with uow:
        workspace = uow.repository.get()
        workspace.set_folders([Path("/h/a")])
        uow.repository.save(workspace)
    with database.session() as session:
        assert views.get_folders(session) == []


def test_the_editor_survives_saving_the_folders(database, tmp_path):
    uow = WorkspaceUnitOfWork(database.session_factory)
    with uow:
        workspace = uow.repository.get()
        workspace.set_editor("vscode", frozenset({"vscode"}))
        uow.repository.save(workspace)
        uow.commit()
    with uow:  # a later save of the folders writes the whole value: the editor must stay
        workspace = uow.repository.get()
        workspace.set_folders([tmp_path])
        uow.repository.save(workspace)
        uow.commit()
    with database.session() as session:
        assert (views.editor(session), views.get_folders(session)) == ("vscode", [str(tmp_path)])
