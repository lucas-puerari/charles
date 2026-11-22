"""Agents and runs get the tool permissions their CLI may use without asking (headless runs cannot ask).

Revision ID: 0013
Revises: 0012
"""

from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("agent", "task"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("allowed_tools", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    for table in ("agent", "task"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("allowed_tools")
