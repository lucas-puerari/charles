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
