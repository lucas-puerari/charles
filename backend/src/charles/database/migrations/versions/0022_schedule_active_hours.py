"""Schedules keep to active hours and days.

``active_from``/``active_to``: ``HH:MM`` local, an interval runs only between them (both or neither);
``weekdays_only``: Monday to Friday only (false for the schedules there are).

Revision ID: 0022
Revises: 0021
"""

from alembic import op
import sqlalchemy as sa

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("schedule") as batch:
        batch.add_column(sa.Column("active_from", sa.String(5), nullable=True))
        batch.add_column(sa.Column("active_to", sa.String(5), nullable=True))
        batch.add_column(sa.Column("weekdays_only", sa.Boolean, nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("schedule") as batch:
        batch.drop_column("weekdays_only")
        batch.drop_column("active_to")
        batch.drop_column("active_from")
