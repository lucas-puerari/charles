"""The mapped metadata matches the migrated schema: no drift between ORM tables and migrations."""

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from charles.database.engine import Database
from charles.database.orm.registry import metadata


def test_orm_metadata_matches_the_migrated_head(tmp_path: Path):
    database = Database(tmp_path / "charles.db")
    try:
        with database.engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), metadata)
    finally:
        database.dispose()
    assert diff == []
