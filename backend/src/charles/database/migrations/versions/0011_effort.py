"""Agents and runs get a reasoning effort level (the CLI's default when empty).

Revision ID: 0011
Revises: 0010
"""

from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("agent", "task"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("effort", sa.String(32)))


def downgrade() -> None:
    for table in ("agent", "task"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("effort")
