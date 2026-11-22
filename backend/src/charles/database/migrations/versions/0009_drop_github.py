"""GitHub is no longer a provider: drop its row and its inbox items.

Runs with foreign keys off (see ``migrate``), so ``ON DELETE SET NULL`` does not fire:
tasks started from a GitHub item are unlinked explicitly first.

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE task SET source_item_id = NULL "
        "WHERE source_item_id IN (SELECT id FROM attention_item WHERE source = 'github')"
    )
    op.execute("DELETE FROM attention_item WHERE source = 'github'")
    op.execute("DELETE FROM provider WHERE kind = 'github'")


def downgrade() -> None:
    """Nothing to restore: the provider row is recreated on demand, items on the next sync."""
