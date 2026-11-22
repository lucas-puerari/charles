"""Alembic environment: always run against the connection passed by ``migrate``."""

from alembic import context

from charles.database.orm.mappers import start_mappers
from charles.database.orm.registry import metadata

start_mappers()

connection = context.config.attributes["connection"]
context.configure(connection=connection, target_metadata=metadata, render_as_batch=True)
with context.begin_transaction():
    context.run_migrations()
