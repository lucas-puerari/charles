"""Providers, attention items and tasks.

Revision ID: 0002
Revises: 0001
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "provider",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("config", sa.JSON, nullable=False),
        sa.Column("secret_ref", sa.String(200)),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("poll_seconds", sa.Integer, nullable=False),
        sa.Column("last_sync_at", TS),
        sa.Column("last_error", sa.String(500)),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "attention_item",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("provider_id", sa.Integer, sa.ForeignKey("provider.id", ondelete="CASCADE")),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("fingerprint", sa.String(300), nullable=False, unique=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("url", sa.String(1000)),
        sa.Column("project", sa.String(300)),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("snooze_until", TS),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("first_seen_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.Column("resolved_at", TS),
    )
    op.create_index("ix_attention_item_provider_id", "attention_item", ["provider_id"])
    op.create_index("ix_attention_item_kind", "attention_item", ["kind"])
    op.create_index("ix_attention_item_state", "attention_item", ["state"])
    op.create_table(
        "task",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("prompt", sa.String(20000), nullable=False),
        sa.Column("project_dir", sa.String(1024), nullable=False),
        sa.Column("cli", sa.String(32)),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("session_id", sa.Integer, sa.ForeignKey("agent_session.id", ondelete="SET NULL")),
        sa.Column("source_item_id", sa.Integer, sa.ForeignKey("attention_item.id", ondelete="SET NULL")),
        sa.Column("result", sa.String(2000)),
        sa.Column("worktree_path", sa.String(1024)),
        sa.Column("pid", sa.Integer),
        sa.Column("exit_code", sa.Integer),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.Column("claimed_at", TS),
        sa.Column("finished_at", TS),
    )
    op.create_index("ix_task_project_dir", "task", ["project_dir"])
    op.create_index("ix_task_status", "task", ["status"])


def downgrade() -> None:
    op.drop_table("task")
    op.drop_table("attention_item")
    op.drop_table("provider")
