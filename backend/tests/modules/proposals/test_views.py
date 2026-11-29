"""Decision insights on SQLite."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from sqlalchemy import insert

from charles.database.orm.tables.proposal import proposal_table
from charles.modules.proposals import views

SINCE = datetime(2026, 11, 1, tzinfo=UTC)
UNTIL = datetime(2026, 11, 8, tzinfo=UTC)


def _proposal(db, key: str, created: datetime, status: str = "resolved", resolved: datetime | None = None) -> None:
    base = {"key": key, "ref": key, "project": "g/app", "title": "t", "reason": "r", "status": status}
    db.execute(
        insert(proposal_table).values(base | {"created_at": created, "updated_at": created, "resolved_at": resolved})
    )


def test_decision_insights(database):
    with database.session() as db:
        _proposal(db, "old", SINCE - timedelta(days=3), resolved=SINCE - timedelta(days=2))  # outside the period
        _proposal(db, "late", SINCE - timedelta(minutes=10), resolved=SINCE + timedelta(minutes=20))
        _proposal(db, "quick", SINCE + timedelta(hours=1), resolved=SINCE + timedelta(hours=1, minutes=10))
        _proposal(db, "waiting", SINCE + timedelta(hours=2), status="open")
        _proposal(db, "slow", SINCE + timedelta(hours=3), resolved=UNTIL)  # asked in the period, resolved after it
        _proposal(db, "after", UNTIL, resolved=UNTIL + timedelta(hours=1))  # after the period
    with database.session() as db:
        report = views.decision_insights(db, SINCE, UNTIL)
    assert (report.asked, report.resolved, report.open) == (3, 2, 1)
    assert report.median_resolve_seconds == 20 * 60


def test_decision_insights_of_an_empty_period(database):
    with database.session() as db:
        report = views.decision_insights(db, SINCE, UNTIL)
    assert (report.asked, report.median_resolve_seconds) == (0, None)
