"""Sessions record the tmux session Charles can type into while their CLI runs in one.

``terminal``: the name of that session on Charles' own tmux server, or null when the session can only be read
(its CLI runs in a terminal Charles does not own, or not at all).

Revision ID: 0019
Revises: 0018
"""

from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_session") as batch:
        batch.add_column(sa.Column("terminal", sa.String(128)))


def downgrade() -> None:
    with op.batch_alter_table("agent_session") as batch:
        batch.drop_column("terminal")
