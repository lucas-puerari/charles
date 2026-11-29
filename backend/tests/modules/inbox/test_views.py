"""Inbox views on SQLite."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from sqlalchemy import event
from sqlalchemy import update

from charles.database.orm.tables.inbox import attention_item_table as t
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


def test_inbox_insights(database):

    since, until = datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 11, 8, tzinfo=UTC)
    after = item_row(database, fingerprint="after", state="done")  # arrived and left after the period
    old = item_row(database, fingerprint="old", state="done")  # arrived and left before the period
    late = item_row(database, fingerprint="late", state="done")  # arrived before, resolved in the period
    new = item_row(database, fingerprint="new", kind="checks_failed")  # arrived in the period, still open
    backlog = item_row(database, fingerprint="backlog", kind="checks_failed", state="snoozed")  # open from before
    with database.session() as db:
        stamps = {
            old: (since - timedelta(days=5), since - timedelta(days=4)),
            after: (until, until + timedelta(hours=1)),
            late: (since - timedelta(hours=1), since + timedelta(hours=2)),
            new: (since + timedelta(days=1), None),
            backlog: (since - timedelta(days=9), None),
        }
        for item_id, (seen, resolved) in stamps.items():
            db.execute(update(t).where(t.c.id == item_id).values(first_seen_at=seen, resolved_at=resolved))
    with database.session() as db:
        report = views.inbox_insights(db, since, until)
    assert (report.arrived, report.resolved, report.open) == (1, 1, 2)
    assert report.median_open_seconds == 3 * 3600
    assert [(f.kind, f.arrived, f.resolved, f.open) for f in report.by_kind] == [
        ("checks_failed", 1, 0, 2),
        ("changes_requested", 0, 1, 0),
    ]


def test_inbox_insights_with_nothing_resolved(database):
    with database.session() as db:
        report = views.inbox_insights(db, datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 11, 8, tzinfo=UTC))
    assert (report.arrived, report.median_open_seconds, report.by_kind) == (0, None, [])
