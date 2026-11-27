"""Schedules run only when something changed.

``change_command``: a shell command whose output fingerprints what the agent works on (none for the schedules there
are); ``change_key``: sha256 of its output when the schedule last fired; ``fired_at`` and ``skipped_at``: when it last
fired, and when it last skipped a time because nothing changed.

Revision ID: 0023
Revises: 0022
"""

from alembic import op
import sqlalchemy as sa

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("schedule") as batch:
        batch.add_column(sa.Column("change_command", sa.String(1000), nullable=True))
        batch.add_column(sa.Column("change_key", sa.String(64), nullable=True))
        batch.add_column(sa.Column("fired_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("skipped_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("schedule") as batch:
        batch.drop_column("skipped_at")
        batch.drop_column("fired_at")
        batch.drop_column("change_key")
        batch.drop_column("change_command")
