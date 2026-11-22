"""Inbox items remember when you last saw them (unread = changed at the source since then).

Items already in the inbox start as seen, so the first view is not a wall of unread rows.

Revision ID: 0007
Revises: 0006
"""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("attention_item") as batch:
        batch.add_column(sa.Column("seen_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE attention_item SET seen_at = updated_at")


def downgrade() -> None:
    with op.batch_alter_table("attention_item") as batch:
        batch.drop_column("seen_at")
