"""Agents (a master prompt for a CLI) and schedules (an agent on a repository at set times).

Revision ID: 0006
Revises: 0005
"""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("cli", sa.String(32), nullable=False),
        sa.Column("master_prompt", sa.String(20000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", name="uq_agent_name"),
    )
    op.create_table(
        "schedule",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("agent_id", sa.Integer, sa.ForeignKey("agent.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_dir", sa.String(1024), nullable=False),
        sa.Column("instructions", sa.String(20000), nullable=False, server_default=""),
        sa.Column("every_minutes", sa.Integer),
        sa.Column("daily_at", sa.String(5)),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("next_run_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_schedule_agent_id", "schedule", ["agent_id"])
    op.create_index("ix_schedule_next_run_at", "schedule", ["next_run_at"])
    with op.batch_alter_table("task") as batch:
        batch.add_column(sa.Column("agent_id", sa.Integer))
        batch.add_column(sa.Column("schedule_id", sa.Integer))
        batch.create_foreign_key("fk_task_agent", "agent", ["agent_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_task_schedule", "schedule", ["schedule_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_task_agent_id", ["agent_id"])
        batch.create_index("ix_task_schedule_id", ["schedule_id"])


def downgrade() -> None:
    with op.batch_alter_table("task") as batch:
        batch.drop_index("ix_task_schedule_id")
        batch.drop_index("ix_task_agent_id")
        batch.drop_constraint("fk_task_schedule", type_="foreignkey")
        batch.drop_constraint("fk_task_agent", type_="foreignkey")
        batch.drop_column("schedule_id")
        batch.drop_column("agent_id")
    op.drop_index("ix_schedule_next_run_at", "schedule")
    op.drop_index("ix_schedule_agent_id", "schedule")
    op.drop_table("schedule")
    op.drop_table("agent")
