"""Prompts are versioned: every edit keeps a revision, and runs record the version they ran with.

Each existing prompt starts at version 1, with one revision holding its current text.

Revision ID: 0015
Revises: 0014
"""

from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("prompt") as batch:
        batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.create_table(
        "prompt_revision",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "prompt_id",
            sa.Integer,
            sa.ForeignKey("prompt.id", ondelete="CASCADE", name="fk_prompt_revision_prompt"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("body", sa.String(20000), nullable=False),
        sa.Column("author", sa.String(100), nullable=False),
        sa.Column("reason", sa.String(2000)),
        sa.Column("evidence", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("prompt_id", "version", name="uq_prompt_revision_version"),
    )
    op.create_index("ix_prompt_revision_prompt_id", "prompt_revision", ["prompt_id"])
    op.execute(
        "INSERT INTO prompt_revision (prompt_id, version, name, body, author, reason, evidence, created_at) "
        "SELECT id, 1, name, body, 'user', NULL, '[]', updated_at FROM prompt"
    )
    with op.batch_alter_table("task") as batch:
        batch.add_column(sa.Column("prompt_id", sa.Integer, nullable=True))
        batch.add_column(sa.Column("prompt_version", sa.Integer, nullable=True))
        batch.create_foreign_key("fk_task_prompt", "prompt", ["prompt_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_task_prompt_id", ["prompt_id"])


def downgrade() -> None:
    with op.batch_alter_table("task") as batch:
        batch.drop_index("ix_task_prompt_id")
        batch.drop_constraint("fk_task_prompt", type_="foreignkey")
        batch.drop_column("prompt_version")
        batch.drop_column("prompt_id")
    op.drop_index("ix_prompt_revision_prompt_id", table_name="prompt_revision")
    op.drop_table("prompt_revision")
    with op.batch_alter_table("prompt") as batch:
        batch.drop_column("version")
