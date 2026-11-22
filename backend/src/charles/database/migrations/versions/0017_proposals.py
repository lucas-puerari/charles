"""Proposals: review threads an agent leaves to the user, with options and a chat; runs that continue them.

Revision ID: 0017
Revises: 0016
"""

from alembic import op
import sqlalchemy as sa

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proposal",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ref", sa.String(300), nullable=False),
        sa.Column("project", sa.String(300), nullable=False),
        sa.Column("thread_url", sa.String(1000), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("reason", sa.String(4000), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("recommended", sa.Integer()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("messages", sa.JSON(), nullable=False),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("task.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_proposal_ref", "proposal", ["ref"])
    op.create_index("ix_proposal_thread_url", "proposal", ["thread_url"])
    op.create_index("ix_proposal_status", "proposal", ["status"])
    with op.batch_alter_table("task") as batch:
        batch.add_column(sa.Column("proposal_id", sa.Integer()))
        batch.add_column(sa.Column("resume_external_id", sa.String(200)))
        batch.create_foreign_key("fk_task_proposal", "proposal", ["proposal_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_task_proposal_id", ["proposal_id"])


def downgrade() -> None:
    with op.batch_alter_table("task") as batch:
        batch.drop_index("ix_task_proposal_id")
        batch.drop_constraint("fk_task_proposal", type_="foreignkey")
        batch.drop_column("resume_external_id")
        batch.drop_column("proposal_id")
    op.drop_table("proposal")
