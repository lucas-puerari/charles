"""Sessions, daily usage and ingest cursors.

Revision ID: 0001
Revises:
"""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_session",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("cli", sa.String(32), nullable=False),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("project_dir", sa.String(1024)),
        sa.Column("title", sa.String(300)),
        sa.Column("model", sa.String(128)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("status_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("last_event_at", sa.DateTime(timezone=True)),
        sa.Column("turns", sa.Integer, nullable=False),
        sa.Column("requests", sa.Integer, nullable=False),
        sa.Column("tokens_in", sa.Integer, nullable=False),
        sa.Column("tokens_out", sa.Integer, nullable=False),
        sa.Column("cache_read", sa.Integer, nullable=False),
        sa.Column("cache_write", sa.Integer, nullable=False),
        sa.Column("cost", sa.Float, nullable=False),
        sa.Column("source_path", sa.String(1024)),
        sa.Column("origin", sa.String(16), nullable=False, server_default="terminal"),
        sa.Column("pid", sa.Integer),
        sa.Column("pid_started", sa.String(64)),
        sa.Column("online", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("cli", "external_id", name="uq_agent_session_cli_external"),
    )
    op.create_index("ix_agent_session_cli", "agent_session", ["cli"])
    op.create_index("ix_agent_session_project_dir", "agent_session", ["project_dir"])
    op.create_index("ix_agent_session_status", "agent_session", ["status"])
    op.create_index("ix_agent_session_last_event_at", "agent_session", ["last_event_at"])
    op.create_index("ix_agent_session_online", "agent_session", ["online"])

    op.create_table(
        "session_usage_daily",
        sa.Column("session_id", sa.Integer, sa.ForeignKey("agent_session.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("requests", sa.Integer, nullable=False),
        sa.Column("turns", sa.Integer, nullable=False),
        sa.Column("tokens_in", sa.Integer, nullable=False),
        sa.Column("tokens_out", sa.Integer, nullable=False),
        sa.Column("cache_read", sa.Integer, nullable=False),
        sa.Column("cache_write", sa.Integer, nullable=False),
        sa.Column("cost", sa.Float, nullable=False),
    )
    op.create_index("ix_session_usage_daily_day", "session_usage_daily", ["day"])

    op.create_table(
        "ingest_cursor",
        sa.Column("source", sa.String(32), primary_key=True),
        sa.Column("key", sa.String(1024), primary_key=True),
        sa.Column("offset", sa.Integer, nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("mtime", sa.Float, nullable=False),
        sa.Column("state", sa.JSON, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ingest_cursor")
    op.drop_table("session_usage_daily")
    op.drop_table("agent_session")
