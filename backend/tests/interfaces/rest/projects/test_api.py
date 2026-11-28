"""Projects API: the workspace's checkouts, main or worktree, and the folders sessions worked in."""

from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import timedelta

import pytest

from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.domain.model import Usage
from tests.conftest import add_session
from tests.utils.repos import fake_home
from tests.utils.repos import make_repo
from tests.utils.repos import make_worktree

TODAY = date.today()  # ruff: ignore[call-date-today] - the cost counts local days back from today
EARLY = datetime(2026, 11, 1, 9, tzinfo=UTC)
LATE = datetime(2026, 11, 20, 9, tzinfo=UTC)


@pytest.fixture
def home(tmp_path, monkeypatch):
    return fake_home(tmp_path, monkeypatch)


def _book(database, session_id: int, cost: float, day: date = TODAY) -> None:
    with database.session() as session:
        session.add(SessionUsageDaily(session_id=session_id, day=day, usage=Usage(requests=1, cost=cost)))


def test_projects_are_main_checkouts_followed_by_their_worktrees_most_active_first(client, database, home):
    work = home / "work"
    app = make_repo(work / "app")
    make_worktree(app, work / "app-feat")
    make_repo(work / "zeta")
    client.put("/api/workspace", json={"folders": [str(work)]})

    main = add_session(database, external_id="a", project_dir=str(app), last_event_at=EARLY)
    run = add_session(
        database,
        external_id="b",
        project_dir=f"{app}/.charles/worktrees/run-3",
        online=True,
        status="waiting",
        last_event_at=LATE,
    )
    add_session(database, external_id="c", project_dir=str(work / "app-feat"), online=True, status="running")
    add_session(database, external_id="d", project_dir=None)
    add_session(database, external_id="e", project_dir=str(work / "zeta"), origin="terminal")  # hidden
    gone = add_session(database, external_id="f", project_dir=str(home / "gone"))
    _book(database, main, 1.0)
    _book(database, run, 2.0)
    _book(database, run, 50.0, TODAY - timedelta(days=40))  # outside the period
    _book(database, gone, 0.5)

    out = client.get("/api/projects").json()
    # The most recently active group first, its main checkout then its worktree; then never active, by path.
    assert [(p["name"], p["kind"], p["in_workspace"]) for p in out] == [
        ("app", "main", True),
        ("app-feat", "worktree", True),
        ("gone", "missing", False),
        ("zeta", "main", True),
    ]
    app_row, feat, gone_row, zeta = out
    assert app_row["path"] == str(app)
    assert (app_row["sessions"], app_row["running"], app_row["needs_you"]) == (2, 1, 1)
    assert app_row["last_activity"].startswith("2026-11-20")
    assert app_row["cost"] == 3.0
    assert app_row["main"] is None
    assert (feat["main"], feat["sessions"], feat["running"], feat["needs_you"]) == (str(app.resolve()), 1, 1, 0)
    assert feat["remote"] == "grp/sub/app"
    assert (gone_row["remote"], gone_row["branch"], gone_row["cost"]) == (None, None, 0.5)
    assert (zeta["sessions"], zeta["last_activity"], zeta["cost"]) == (0, None, 0.0)  # its one session is hidden
    assert client.get("/api/projects?days=0").status_code == 422


def test_a_session_outside_the_workspace_in_a_checkout_still_says_its_kind(client, database, home):
    other = make_repo(home / "other")
    add_session(database, project_dir=str(other))
    (project,) = client.get("/api/projects").json()
    assert (project["kind"], project["in_workspace"]) == ("main", False)
    assert client.get("/api/projects").json() == [project]


def test_a_symlinked_workspace_folder_is_one_project(client, database, home):
    app = make_repo(home / "work" / "app")
    (home / "link").symlink_to(home / "work")
    client.put("/api/workspace", json={"folders": [str(home / "work")]})
    add_session(database, project_dir=str(home / "link" / "app"))
    (project,) = client.get("/api/projects").json()
    assert project["path"] == str(home / "link" / "app")  # as the sessions recorded it: the filter matches it
    assert (project["in_workspace"], project["sessions"]) == (True, 1)
    assert app.exists()


def test_a_workspace_folder_sessions_ran_in_is_a_project_of_its_own_kind(client, database, home):
    work = home / "work"
    make_repo(work / "app")
    (work / "notes").mkdir(parents=True)
    client.put("/api/workspace", json={"folders": [str(work)]})
    add_session(database, external_id="a", project_dir=str(work), last_event_at=LATE)
    add_session(database, external_id="b", project_dir=str(work / "notes"), last_event_at=EARLY)
    out = client.get("/api/projects").json()
    assert [(p["name"], p["kind"], p["in_workspace"]) for p in out] == [
        ("work", "workspace", True),
        ("notes", "folder", True),  # a plain folder in the workspace: no checkout, but not outside it
        ("app", "main", True),
    ]
