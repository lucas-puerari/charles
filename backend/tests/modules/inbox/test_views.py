"""Inbox views on SQLite."""

from sqlalchemy import event

from charles.modules.inbox import views
from tests.utils.proposals import item_row


def test_open_item_for_a_ref(database):
    item_row(database, fingerprint="done", state="done", payload={"ref": "g/app!7"})  # left the inbox
    item_row(database, fingerprint="other", payload={"ref": "g/app!8"})
    first = item_row(database, fingerprint="first", payload={"ref": "g/app!7"})
    item_row(database, fingerprint="second", kind="checks_failed", payload={"ref": "g/app!7"})
    item_row(database, fingerprint="snoozed", state="snoozed", payload={"ref": "g/app!9"})
    with database.session() as db:
        assert views.open_item_for(db, "g/app!7").id == first
        assert views.open_item_for(db, "g/app!9") is None
        assert views.open_item_for(db, "run-3") is None


def test_open_item_for_a_ref_reads_one_row(database):
    item_row(database, fingerprint="other", payload={"ref": "g/app!8"})
    item_row(database, fingerprint="first", payload={"ref": "g/app!7"})
    statements = []

    def record(_conn, _cursor, statement, *_args):
        statements.append(statement)

    with database.session() as db:
        event.listen(database.engine, "before_cursor_execute", record)
        try:
            assert views.open_item_for(db, "g/app!7") is not None
        finally:
            event.remove(database.engine, "before_cursor_execute", record)
    [query] = [s for s in statements if "attention_item" in s]
    assert "json_extract" in query  # filtered in SQL, not by loading every open item
    assert "LIMIT" in query
