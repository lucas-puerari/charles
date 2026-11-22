"""Providers work through their CLI: no stored credential, cached CLI status, one row per kind.

Revision ID: 0003
Revises: 0002
"""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM attention_item WHERE provider_id IS NOT NULL")
    op.execute("DELETE FROM provider")
    with op.batch_alter_table("provider") as batch:
        batch.drop_column("secret_ref")
        batch.drop_column("name")
        batch.add_column(sa.Column("status", sa.JSON, nullable=False, server_default="{}"))
        batch.create_unique_constraint("uq_provider_kind", ["kind"])


def downgrade() -> None:
    with op.batch_alter_table("provider") as batch:
        batch.drop_constraint("uq_provider_kind", type_="unique")
        batch.drop_column("status")
        batch.add_column(sa.Column("name", sa.String(100), nullable=False, server_default=""))
        batch.add_column(sa.Column("secret_ref", sa.String(200)))
