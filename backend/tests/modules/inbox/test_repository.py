"""Inbox repository and views on the real schema."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from charles.core.exceptions import NotFoundError
from charles.modules.inbox import views
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.inbox.domain.model import Reported
from charles.modules.inbox.service.unit_of_work import InboxUnitOfWork
from charles.modules.providers.domain.model import Provider
from charles.modules.providers.service.unit_of_work import ProvidersUnitOfWork

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)


@pytest.fixture
def provider_id(database):
    uow = ProvidersUnitOfWork(database.session_factory)
    with uow:
        gitlab = Provider.register("gitlab", AT)
        uow.repository.add(gitlab)
        uow.commit()
        return gitlab.id


def add(database, provider_id, *refs):
    uow = InboxUnitOfWork(database.session_factory)
    with uow:
        items = [
            AttentionItem.report(provider_id=provider_id, source="gitlab", reported=Reported("k", ref, ref), at=AT)
            for ref in refs
        ]
        for i in items:
            uow.repository.add(i)
        uow.commit()
        assert len(uow.collect_new_events()) == len(refs)
        return [i.id for i in items]


def test_repository(database, provider_id):
    a, b, c = add(database, provider_id, "a", "b", "c")
    uow = InboxUnitOfWork(database.session_factory)
    with uow:
        assert [i.id for i in uow.repository.for_provider(provider_id)] == [a, b, c]
        assert uow.repository.for_provider(provider_id + 1) == []
        assert [i.id for i in uow.repository.with_ids([a, c, 999])] == [a, c]
        assert len(uow.repository.get_all()) == 3
        uow.repository.get_by_id(b).dismiss(AT)
        uow.repository.delete(uow.repository.get_by_id(c))
        uow.commit()
    with uow:
        detached = uow.repository.detach(uow.repository.get_by_id(b))
    assert (detached.state, detached.payload) == ("done", {"ref": "b", "closed_by": "user"})  # readable after
    with database.session() as session, pytest.raises(NotFoundError, match="Item not found"):
        views.get_item(session, c)


def test_views(database, provider_id):
    a, b, c, d = add(database, provider_id, "a", "b", "c", "d")
    uow = InboxUnitOfWork(database.session_factory)
    with uow:
        repo = uow.repository
        repo.get_by_id(a).updated_at = AT + timedelta(minutes=1)
        repo.get_by_id(b).snooze(AT + timedelta(hours=2))
        repo.get_by_id(c).snooze(AT + timedelta(hours=1))
        repo.get_by_id(d).dismiss(AT)
        uow.commit()
    with database.session() as session:
        assert views.get_item(session, a).ref == "a"
        assert [i.id for i in views.open_items(session, AT)] == [a]
        assert [i.id for i in views.snoozed_items(session, AT)] == [c, b]  # soonest back first
        later = AT + timedelta(hours=1)
        assert [i.id for i in views.open_items(session, later)] == [a, c]  # c's time has come
        assert [i.id for i in views.snoozed_items(session, later)] == [b]
        assert views.open_count(session, provider_id) == 3
        assert views.open_count(session, provider_id + 1) == 0
