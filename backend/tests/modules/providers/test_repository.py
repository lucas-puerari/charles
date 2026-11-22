"""Provider repository and views on the real schema."""

from datetime import UTC
from datetime import datetime

import pytest

from charles.core.exceptions import NotFoundError
from charles.modules.providers import views
from charles.modules.providers.domain.model import Provider
from charles.modules.providers.service.unit_of_work import ProvidersUnitOfWork

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)


def test_add_load_change_delete(database):
    uow = ProvidersUnitOfWork(database.session_factory)
    with uow:
        uow.repository.add(Provider.register("gitlab", AT))
        uow.repository.add(Provider(kind="notion_tasks", created_at=AT, config={"source_id": "ds"}))
        uow.commit()
    with uow:
        gitlab = uow.repository.get_by_kind("gitlab")
        assert gitlab.events == []  # loaded aggregates start with no pending events
        gitlab.configure(config={"host": "gl.example"}, poll_seconds=None)
        assert uow.repository.get_by_kind("jira") is None
        assert sorted(p.kind for p in uow.repository.get_all()) == ["gitlab", "notion_tasks"]
        uow.commit()
    with database.session() as session:
        stored = views.get_provider(session, "gitlab")
        assert (stored.config, stored.poll_seconds) == ({"host": "gl.example"}, 300)
        assert views.provider_by_id(session, stored.id) is stored
        assert views.provider_by_id(session, 999) is None
        assert [p.kind for p in views.list_providers(session)] == ["gitlab", "notion_tasks"]
    with uow:
        uow.repository.delete(uow.repository.get_by_id(stored.id))
        uow.commit()
    with database.session() as session:
        assert views.find_provider(session, "gitlab") is None
        with pytest.raises(NotFoundError):
            views.get_provider(session, "gitlab")
        with pytest.raises(NotFoundError):  # not a catalog kind, whatever is stored
            views.get_provider(session, "jira")
