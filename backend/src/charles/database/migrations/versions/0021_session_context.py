"""Sessions record how full their context is: the tokens their last request sent.

``context_tokens``: input, cache read and cache write of the last request of the main conversation (0 until the
next request after this migration; subagents' requests do not count).

Revision ID: 0021
Revises: 0020
"""

from alembic import op
import sqlalchemy as sa

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_session") as batch:
        batch.add_column(sa.Column("context_tokens", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("agent_session") as batch:
        batch.drop_column("context_tokens")
