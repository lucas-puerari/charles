"""Migrations that rebuild tables keep the rows and links they do not mean to change."""

from contextlib import closing
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
import pytest

from charles.database.engine import MIGRATIONS_DIR
from charles.database.engine import Database
from charles.database.engine import make_engine
from charles.database.engine import migrate

T = "2026-11-17 10:00:00.000000"


def _upgrade_to(engine, revision: str) -> None:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, revision)


def test_0008_moves_master_prompts_and_keeps_schedules(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0007")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executemany(
            "INSERT INTO agent (id, name, cli, master_prompt, created_at, updated_at) VALUES (?, ?, 'claude', ?, ?, ?)",
            [(1, "Reviewer", "You review", T, T), (2, "Author", "You fix", T, T)],
        )
        conn.execute(
            "INSERT INTO schedule (id, agent_id, project_dir, instructions, every_minutes, enabled, created_at,"
            " updated_at) VALUES (1, 1, '/w', '', 10, 1, ?, ?)",
            (T, T),
        )
        conn.execute(
            "INSERT INTO task (id, title, prompt, project_dir, mode, status, agent_id, schedule_id, created_at,"
            " updated_at) VALUES (1, 't', 'p', '/w', 'auto', 'done', 1, 1, ?, ?)",
            (T, T),
        )

    database = Database(path)  # migrates to head
    database.dispose()

    with closing(sqlite3.connect(path)) as conn, conn:
        rows = conn.execute(
            "SELECT agent.name, prompt.name, prompt.body FROM agent JOIN prompt ON prompt.id = agent.prompt_id"
            " ORDER BY agent.id"
        ).fetchall()
        assert rows == [("Reviewer", "Reviewer", "You review"), ("Author", "Author", "You fix")]
        assert conn.execute("SELECT agent_id FROM schedule").fetchall() == [(1,)]
        assert conn.execute("SELECT agent_id, schedule_id FROM task").fetchall() == [(1, 1)]
        columns = {r[1]: r[3] for r in conn.execute("PRAGMA table_info(agent)")}
        assert "master_prompt" not in columns
        assert columns["prompt_id"] == 1  # NOT NULL
        assert conn.execute("PRAGMA foreign_key_list(agent)").fetchone()[2] == "prompt"


def _seed_retrospective(conn, *, shared: bool) -> tuple[int, int, int]:
    """What 0016 seeded and a retrospective left: its prompt, agent, setting, a schedule and a run; ids."""
    conn.execute(
        "INSERT INTO prompt (name, body, version, created_at, updated_at) VALUES ('Retrospective', 'b', 1, ?, ?)",
        (T, T),
    )
    prompt_id = conn.execute("SELECT id FROM prompt WHERE name = 'Retrospective'").fetchone()[0]
    conn.execute(
        "INSERT INTO prompt_revision (prompt_id, version, name, body, author, evidence, created_at)"
        " VALUES (?, 1, 'Retrospective', 'b', 'user', '[]', ?)",
        (prompt_id, T),
    )
    conn.execute(
        "INSERT INTO agent (name, cli, prompt_id, created_at, updated_at) VALUES ('Retrospective', 'claude', ?, ?, ?)",
        (prompt_id, T, T),
    )
    agent_id = conn.execute("SELECT id FROM agent WHERE name = 'Retrospective'").fetchone()[0]
    if shared:
        conn.execute(
            "INSERT INTO agent (name, cli, prompt_id, created_at, updated_at) VALUES ('Mine', 'pi', ?, ?, ?)",
            (prompt_id, T, T),
        )
    conn.execute(
        "INSERT INTO setting (key, value) VALUES ('retrospective', ?)",
        (f'{{"prompt_id": {prompt_id}, "agent_id": {agent_id}}}',),
    )
    conn.execute(
        "INSERT INTO schedule (agent_id, every_minutes, enabled, created_at, updated_at) VALUES (?, 60, 1, ?, ?)",
        (agent_id, T, T),
    )
    conn.execute(
        "INSERT INTO task (title, prompt, project_dir, mode, status, agent_id, prompt_id, created_at, updated_at)"
        " VALUES ('retro', 'p', '/w', 'auto', 'done', ?, ?, ?, ?)",
        (agent_id, prompt_id, T, T),
    )
    conn.execute(
        "INSERT INTO task (title, prompt, project_dir, mode, status, created_at, updated_at)"
        " VALUES ('other', 'p', '/w', 'auto', 'done', ?, ?)",
        (T, T),
    )
    return prompt_id, agent_id, conn.execute("SELECT id FROM task WHERE title = 'other'").fetchone()[0]


@pytest.mark.parametrize("shared", [False, True])
def test_0020_removes_the_retrospective_and_agent_edits(tmp_path: Path, shared: bool):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0019")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        prompt_id, agent_id, other = _seed_retrospective(conn, shared=shared)
    Database(path).dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        assert conn.execute("SELECT value FROM setting WHERE key = 'retrospective'").fetchone() is None
        assert conn.execute("SELECT id FROM agent WHERE id = ?", (agent_id,)).fetchone() is None
        assert conn.execute("SELECT id FROM schedule").fetchall() == []
        assert conn.execute("SELECT id FROM task").fetchall() == [(other,)]  # its run is gone, others stay
        kept = conn.execute("SELECT name FROM prompt WHERE id = ?", (prompt_id,)).fetchone()
        assert kept == (("Retrospective",) if shared else None)  # another agent still uses it
        columns = {r[1] for r in conn.execute("PRAGMA table_info(prompt_revision)")}
        assert {"author", "evidence"}.isdisjoint(columns)
    engine = make_engine(path)
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0019")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        columns = {r[1] for r in conn.execute("PRAGMA table_info(prompt_revision)")}
        assert {"author", "evidence"} <= columns


def test_0020_without_a_retrospective(tmp_path: Path):
    path = tmp_path / "charles.db"
    Database(path).dispose()  # a new database: 0016 seeds nothing, 0020 has nothing to remove
    with closing(sqlite3.connect(path)) as conn, conn:
        assert conn.execute("SELECT id FROM agent").fetchall() == []
        assert conn.execute("SELECT value FROM setting WHERE key = 'retrospective'").fetchone() is None


def test_migrate_refuses_broken_foreign_keys(tmp_path: Path):
    path = tmp_path / "charles.db"
    Database(path).dispose()
    with closing(sqlite3.connect(path)) as conn, conn:  # foreign keys are off on a plain connection
        conn.execute(
            "INSERT INTO schedule (agent_id, enabled, created_at, updated_at) VALUES (42, 1, ?, ?)",
            (T, T),
        )
    engine = make_engine(path)
    with pytest.raises(RuntimeError, match="broke foreign keys"):
        migrate(engine)
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()


def test_0009_drops_github_and_unlinks_its_tasks(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0008")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executemany(
            "INSERT INTO provider (kind, config, enabled, poll_seconds, created_at, status) VALUES (?, '{}', 0, 300, ?, '{}')",
            [("github", T), ("gitlab", T)],
        )
        conn.executemany(
            "INSERT INTO attention_item (id, fingerprint, source, kind, title, state, payload, first_seen_at, updated_at)"
            " VALUES (?, ?, ?, 'review_requested', 't', 'open', '{}', ?, ?)",
            [(1, "1:a", "github", T, T), (2, "2:b", "gitlab", T, T)],
        )
        conn.executemany(
            "INSERT INTO task (title, prompt, project_dir, mode, status, source_item_id, created_at, updated_at)"
            " VALUES ('t', 'p', '/w', 'auto', 'done', ?, ?, ?)",
            [(1, T, T), (2, T, T)],
        )

    Database(path).dispose()

    with closing(sqlite3.connect(path)) as conn, conn:
        assert conn.execute("SELECT kind FROM provider").fetchall() == [("gitlab",)]
        assert conn.execute("SELECT source FROM attention_item").fetchall() == [("gitlab",)]
        assert conn.execute("SELECT source_item_id FROM task ORDER BY id").fetchall() == [(None,), (2,)]


def test_0010_adds_models_and_drops_schedule_repository(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0009")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("INSERT INTO prompt (id, name, body, created_at, updated_at) VALUES (1, 'p', 'b', ?, ?)", (T, T))
        conn.execute(
            "INSERT INTO agent (id, name, cli, prompt_id, created_at, updated_at) VALUES (1, 'a', 'pi', 1, ?, ?)",
            (T, T),
        )
        conn.execute(
            "INSERT INTO schedule (id, agent_id, project_dir, instructions, daily_at, enabled, created_at,"
            " updated_at) VALUES (1, 1, '/w', 'extra', '09:00', 1, ?, ?)",
            (T, T),
        )
        conn.execute(
            "INSERT INTO task (id, title, prompt, project_dir, mode, status, agent_id, schedule_id, created_at,"
            " updated_at) VALUES (1, 't', 'p', '/w', 'auto', 'done', 1, 1, ?, ?)",
            (T, T),
        )

    Database(path).dispose()

    with closing(sqlite3.connect(path)) as conn, conn:
        columns = {table: {r[1] for r in conn.execute(f"PRAGMA table_info({table})")} for table in ("agent", "task")}
        assert {"model"} <= columns["agent"]
        assert {"model"} <= columns["task"]
        schedule_columns = {r[1] for r in conn.execute("PRAGMA table_info(schedule)")}
        assert not {"project_dir", "instructions"} & schedule_columns
        assert conn.execute("SELECT id, agent_id, daily_at, enabled FROM schedule").fetchall() == [(1, 1, "09:00", 1)]
        assert conn.execute("SELECT schedule_id, model FROM task").fetchall() == [(1, None)]
        assert conn.execute("SELECT model FROM agent WHERE name = 'a'").fetchall() == [(None,)]


def test_0011_adds_effort(tmp_path: Path):
    path = tmp_path / "charles.db"
    Database(path).dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        for table in ("agent", "task"):
            assert "effort" in {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def test_0012_adds_headless_false_to_existing_sessions(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0011")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(
            "INSERT INTO agent_session (id, cli, external_id, status, turns, requests, tokens_in, tokens_out,"
            " cache_read, cache_write, cost, origin, online) VALUES (1, 'claude', 'x', 'idle', 0, 0, 0, 0, 0, 0, 0,"
            " 'terminal', 0)"
        )

    Database(path).dispose()

    with closing(sqlite3.connect(path)) as conn, conn:
        assert conn.execute("SELECT headless FROM agent_session").fetchall() == [(0,)]
        columns = {r[1]: r[3] for r in conn.execute("PRAGMA table_info(agent_session)")}
        assert columns["headless"] == 1  # NOT NULL


def test_0015_versions_existing_prompts_and_preserves_tasks_on_downgrade(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0014")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("INSERT INTO prompt (name, body, created_at, updated_at) VALUES ('mine', 'old', ?, ?)", (T, T))
        prompt_id = conn.execute("SELECT id FROM prompt WHERE name = 'mine'").fetchone()[0]
        conn.execute(
            "INSERT INTO task (title, prompt, project_dir, mode, status, created_at, updated_at) "
            "VALUES ('work', 'old', '/w', 'auto', 'done', ?, ?)",
            (T, T),
        )
    engine = make_engine(path)
    _upgrade_to(engine, "0015")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        assert conn.execute("SELECT version FROM prompt WHERE id = ?", (prompt_id,)).fetchone() == (1,)
        assert conn.execute(
            "SELECT version, name, body, author, reason, evidence, created_at FROM prompt_revision WHERE prompt_id = ?",
            (prompt_id,),
        ).fetchone() == (1, "mine", "old", "user", None, "[]", T)
        assert conn.execute("SELECT title, prompt_id, prompt_version FROM task").fetchall() == [("work", None, None)]
    engine = make_engine(path)
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0014")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        assert conn.execute("SELECT title FROM task").fetchall() == [("work",)]
        assert conn.execute("SELECT name, body FROM prompt WHERE id = ?", (prompt_id,)).fetchone() == ("mine", "old")
        assert "prompt_version" not in {r[1] for r in conn.execute("PRAGMA table_info(task)")}
        assert "version" not in {r[1] for r in conn.execute("PRAGMA table_info(prompt)")}


def test_0014_seeds_session_prompts_without_clobbering_names(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0013")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(
            "INSERT INTO prompt (name, body, created_at, updated_at)"
            " VALUES ('Work on a task', 'mine', '2026-01-01', '2026-01-01')"
        )

    Database(path).dispose()

    with closing(sqlite3.connect(path)) as conn, conn:
        rows = dict(conn.execute("SELECT name, use_for FROM prompt").fetchall())
        body = conn.execute("SELECT body FROM prompt WHERE name = 'Work on a task'").fetchone()[0]
    assert len(rows) == 9  # the session prompts and yours (no Retrospective since 0020)
    assert rows["Work on a task"] is None  # yours stays as it was
    assert body == "mine"
    assert rows["Review a merge request"] == "review_requested"


def test_0018_structures_options_keys_threads_and_downgrades(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0017")
    engine.dispose()
    url = "https://gitlab.example/g/app/-/merge_requests/7#note_1"
    rows = [
        # Two active proposals on one thread (the same thread from the diff tab): the newest stays active.
        (1, url, '["A", "B"]', "open", "2026-11-17 10:00:00"),
        (2, url.replace("/7#", "/7/diffs#"), '["C", "D"]', "answered", "2026-11-17 11:00:00"),
        (3, url, '["E", "F"]', "resolved", "2026-11-16 10:00:00"),
        (4, "not a thread", '["G", "H"]', "open", "2026-11-17 12:00:00"),
    ]
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executemany(
            "INSERT INTO proposal (id, ref, project, thread_url, title, reason, options, status, messages,"
            " created_at, updated_at) VALUES (?, 'g/app!7', 'g/app', ?, 't', 'r', ?, ?, '[]', ?, ?)",
            [(i, u, o, s, at, at) for i, u, o, s, at in rows],
        )
    database = Database(path)  # migrates to head
    database.engine.dispose()
    with closing(sqlite3.connect(path)) as conn:
        got = conn.execute("SELECT id, kind, key, url, options, status FROM proposal ORDER BY id").fetchall()
        key = "gitlab:gitlab.example/g/app!7#1"
        assert [(r[0], r[1], r[2], r[5]) for r in got] == [
            (1, "gitlab", key, "resolved"),
            (2, "gitlab", key, "answered"),
            (3, "gitlab", key, "resolved"),
            (4, "gitlab", "legacy:4", "open"),
        ]
        assert got[0][4] == '[{"label": "A", "detail": null}, {"label": "B", "detail": null}]'
        with pytest.raises(sqlite3.IntegrityError):  # one active proposal per key
            conn.execute("UPDATE proposal SET status = 'open' WHERE id = 1")
        conn.execute(
            'UPDATE proposal SET options = \'[{"label": "A", "detail": "fast"}, {"label": "B"}]\' WHERE id = 4'
        )
        conn.commit()
    engine = make_engine(path)
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0017")
    engine.dispose()
    with closing(sqlite3.connect(path)) as conn:
        options = dict(conn.execute("SELECT id, options FROM proposal").fetchall())
        assert options[1] == '["A", "B"]'
        assert options[4] == '["A: fast", "B"]'
        assert conn.execute("SELECT thread_url FROM proposal WHERE id = 2").fetchone()[0].endswith("/7/diffs#note_1")


def test_0027_drops_the_trigger_suffix_from_run_and_session_titles(tmp_path: Path):
    path = tmp_path / "charles.db"
    engine = make_engine(path)
    _upgrade_to(engine, "0026")
    engine.dispose()
    titles = ["Reviewer (scheduled)", "Author (manual)", "Fix (manual) login", "Reviewer (Scheduled)", "Plain"]
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executemany(
            "INSERT INTO task (id, title, prompt, project_dir, mode, status, created_at, updated_at)"
            " VALUES (?, ?, 'p', '/w', 'auto', 'done', ?, ?)",
            [(i, t, T, T) for i, t in enumerate(titles, 1)],
        )
        conn.executemany(
            "INSERT INTO agent_session (id, cli, external_id, title, status, turns, requests, tokens_in, tokens_out,"
            " cache_read, cache_write, cost) VALUES (?, 'claude', ?, ?, 'done', 0, 0, 0, 0, 0, 0, 0)",
            [(i, f"x{i}", t) for i, t in enumerate(titles, 1)],
        )
    database = Database(path)  # migrates to head
    database.dispose()
    expected = ["Reviewer", "Author", "Fix (manual) login", "Reviewer (Scheduled)", "Plain"]
    with closing(sqlite3.connect(path)) as conn:
        for table in ("task", "agent_session"):
            assert [r[0] for r in conn.execute(f"SELECT title FROM {table} ORDER BY id")] == expected
