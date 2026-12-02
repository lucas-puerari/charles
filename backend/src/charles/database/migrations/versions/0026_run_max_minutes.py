"""A schedule can limit how long its runs take: ``schedule.max_run_minutes``, copied to each run it fires.

``task.max_run_minutes``: past it, the runner closes the run as failed (none: no limit, as every run so far).

Revision ID: 0026
Revises: 0025
"""

from alembic import op
import sqlalchemy as sa

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("schedule") as batch:
        batch.add_column(sa.Column("max_run_minutes", sa.Integer(), nullable=True))
    with op.batch_alter_table("task") as batch:
        batch.add_column(sa.Column("max_run_minutes", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("task") as batch:
        batch.drop_column("max_run_minutes")
    with op.batch_alter_table("schedule") as batch:
        batch.drop_column("max_run_minutes")
