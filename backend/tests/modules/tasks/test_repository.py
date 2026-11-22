"""Tasks repository, views and the queue service on the real schema."""

import pytest

from charles.core import clock
from charles.core.exceptions import NotFoundError
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.tasks import views
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service.unit_of_work import TasksUnitOfWork
from tests.conftest import add_session


def add(database, **kw) -> int:
    with database.session() as db:
        task = Task(title="t", prompt="p", project_dir="/w", created_at=clock.now(), updated_at=clock.now(), **kw)
        db.add(task)
        db.flush()
        return task.id


def test_latest_runs_for_items(database):
    with database.session() as db:
        items = [
            AttentionItem(
                source="gitlab",
                kind="checks_failed",
                fingerprint=str(n),
                title=str(n),
                state="open",
                payload={},
                first_seen_at=clock.now(),
                updated_at=clock.now(),
            )
            for n in range(3)
        ]
        db.add_all(items)
        db.flush()
        ids = [item.id for item in items]
        runs = []
        for item_id in [ids[0], ids[1], ids[0], ids[1], ids[1]]:
            run = Task(
                title="t",
                prompt="p",
                project_dir="/w",
                source_item_id=item_id,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            db.add(run)
            db.flush()
            runs.append(run.id)
        assert views.latest_runs_for_items(db, []) == {}
        latest = views.latest_runs_for_items(db, [*ids, 999])
        assert {item_id: run.id for item_id, run in latest.items()} == {ids[0]: runs[2], ids[1]: runs[4]}


def test_store_find_and_delete_runs(database):
    uow = TasksUnitOfWork(database.session_factory)
    with uow:
        task = Task(title="t", prompt="p", project_dir="/w", created_at=clock.now(), updated_at=clock.now())
        uow.repository.add(task)
        uow.commit()
        run_id = task.id
    with database.session() as db:
        assert views.get_run(db, run_id).status == "queued"
        with pytest.raises(NotFoundError, match="Run not found"):
            views.get_run(db, 999)
    with uow:
        assert [t.id for t in uow.repository.get_all()] == [run_id]
        uow.repository.delete(uow.repository.get_by_id(run_id))
        uow.commit()
    with uow:
        assert uow.repository.get_all() == []


def test_running_queued_and_their_sessions(database):
    later = add(database, status="queued")
    earlier = add(database, status="queued")
    with database.session() as db:  # created_at decides the order, not the id
        db.get(Task, earlier).created_at = db.get(Task, later).created_at.replace(year=2020)
    sid = add_session(database, cli="claude", external_id="ext-1")
    running = add(database, status="running", session_id=sid)
    add(database, status="done")
    uow = TasksUnitOfWork(database.session_factory)
    with uow:
        repository = uow.repository
        assert [t.id for t in repository.running()] == [running]
        assert [t.id for t in repository.queued()] == [earlier, later]
        assert repository.session_external_ids([sid, 999]) == {"ext-1"}
        assert repository.session_external_ids([]) == set()
