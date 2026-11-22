"""Agents and runs get a model; schedules are no longer bound to a repository and lose their instructions.

Runs with foreign keys off (see ``migrate``): rebuilding ``schedule`` must not touch its runs.

Revision ID: 0010
Revises: 0009
"""

from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent", sa.Column("model", sa.String(200)))
    op.add_column("task", sa.Column("model", sa.String(200)))
    with op.batch_alter_table("schedule") as batch:
        batch.drop_column("project_dir")
        batch.drop_column("instructions")


def downgrade() -> None:
    with op.batch_alter_table("schedule") as batch:
        batch.add_column(sa.Column("project_dir", sa.String(1024), nullable=False, server_default=""))
        batch.add_column(sa.Column("instructions", sa.String(20000), nullable=False, server_default=""))
    with op.batch_alter_table("task") as batch:
        batch.drop_column("model")
    with op.batch_alter_table("agent") as batch:
        batch.drop_column("model")
