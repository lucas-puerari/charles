"""Request-scoped dependency providers."""

from typing import Annotated

from fastapi import Depends
from fastapi import Request

from charles.app import bootstrap
from charles.app.settings import Settings
from charles.core.messagebus import MessageBus
from charles.database.engine import Database


def get_database(request: Request) -> Database:
    """The database the app was created with."""
    database: Database = request.app.state.database
    return database


def get_settings(request: Request) -> Settings:
    """The settings the app was created with."""
    settings: Settings = request.app.state.settings
    return settings


def get_bus(request: Request) -> MessageBus:
    """A fresh message bus per request.

    Units of work hold their session while in use, so requests (served on worker threads) never share one.
    Building it only binds handlers to dependencies: cheap next to the database work of the request.
    """
    return bootstrap.bootstrap(get_database(request))


DatabaseDep = Annotated[Database, Depends(get_database)]
MessageBusDep = Annotated[MessageBus, Depends(get_bus)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
