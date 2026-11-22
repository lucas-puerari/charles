"""Write rows of the ``setting`` key/value table directly (what the app would have saved)."""

from typing import Any

from sqlalchemy.dialects.sqlite import insert

from charles.database.orm.tables.setting import setting_table


def put_setting(database, key: str, value: dict[str, Any]) -> None:
    """Insert or replace the value of ``key``."""
    statement = insert(setting_table).values(key=key, value=value)
    with database.session() as db:
        db.execute(statement.on_conflict_do_update(index_elements=["key"], set_={"value": value}))


def allow_folders(database, folders) -> None:
    """Make ``folders`` the workspace folders (tests run outside the home folder)."""
    put_setting(database, "workspace", {"folders": [str(f) for f in folders]})


def turn_off_cli(database, cli: str) -> None:
    """Turn an agent CLI off, as Settings does."""
    from charles.app.bootstrap import bootstrap
    from charles.modules.workspace.domain.commands import SetCliEnabled

    bootstrap(database).handle(SetCliEnabled(cli=cli, enabled=False))
