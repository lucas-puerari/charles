"""Notion splits into a tasks provider and a docs provider, each with its own entry point.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE provider SET kind = 'notion_tasks' WHERE kind = 'notion'")
    op.execute("UPDATE attention_item SET source = 'notion_tasks' WHERE source = 'notion'")


def downgrade() -> None:
    op.execute("DELETE FROM provider WHERE kind = 'notion_docs'")
    op.execute("UPDATE provider SET kind = 'notion' WHERE kind = 'notion_tasks'")
    op.execute("UPDATE attention_item SET source = 'notion' WHERE source = 'notion_tasks'")
