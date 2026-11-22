"""SQLite engine (WAL, foreign keys, busy timeout) and schema migrations."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy import create_engine
from sqlalchemy import event
from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _on_connect(dbapi_conn: sqlite3.Connection, _record: Any) -> None:  # ruff: ignore[any-type]
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=10000")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()


def make_engine(db_path: Path) -> Engine:
    """Create the engine, making the parent directory private if it is new."""
    db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    event.listen(engine, "connect", _on_connect)
    return engine


def migrate(engine: Engine) -> None:
    """Bring the schema to the latest revision (idempotent).

    Foreign keys are off while migrating, as SQLite requires for table rebuilds: with them on,
    dropping the old copy of a table fires its ``ON DELETE`` actions on the rows that point to it.
    A foreign key check runs before they are turned back on.

    Raises:
        RuntimeError: The migrated data breaks a foreign key.
    """
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.connect() as conn:
        raw = conn.connection.driver_connection
        assert isinstance(raw, sqlite3.Connection)  # ruff: ignore[assert] - SQLite only
        raw.execute("PRAGMA foreign_keys=OFF")
        try:
            with conn.begin():
                cfg.attributes["connection"] = conn
                command.upgrade(cfg, "head")
                broken = conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if broken:
                    raise RuntimeError(f"migration broke foreign keys: {broken[:5]}")
        finally:
            raw.execute("PRAGMA foreign_keys=ON")


class Database:
    """Engine plus session factory."""

    def __init__(self, db_path: Path) -> None:
        """Open (and migrate) the database at ``db_path``; the domain models are mapped first (``start_mappers``)."""
        self.engine = make_engine(db_path)
        migrate(self.engine)
        self._factory = sessionmaker(self.engine, expire_on_commit=False)

    @property
    def session_factory(self) -> sessionmaker[Session]:
        """Factory of plain sessions, for Units of Work (which commit explicitly)."""
        return self._factory

    @contextmanager
    def session(self) -> Generator[Session]:
        """Transactional session: commit on success, rollback on error.

        Yields:
            The open session.
        """
        with self._factory() as s, s.begin():
            yield s

    def dispose(self) -> None:
        """Close all pooled connections."""
        self.engine.dispose()
