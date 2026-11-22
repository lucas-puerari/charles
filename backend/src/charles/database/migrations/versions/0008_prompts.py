"""Prompts: named master prompts that agents point to. Every agent has one.

Each agent's own master prompt becomes a prompt with the agent's name, linked to it.
Runs with foreign keys off (see ``migrate``): rebuilding ``agent`` must not cascade to schedules.

Revision ID: 0008
Revises: 0007
"""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prompt",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("body", sa.String(20000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", name="uq_prompt_name"),
    )
    op.execute(
        "INSERT INTO prompt (name, body, created_at, updated_at) "
        "SELECT name, master_prompt, created_at, updated_at FROM agent"
    )
    with op.batch_alter_table("agent") as batch:
        batch.add_column(sa.Column("prompt_id", sa.Integer))
    op.execute("UPDATE agent SET prompt_id = (SELECT prompt.id FROM prompt WHERE prompt.name = agent.name)")
    with op.batch_alter_table("agent") as batch:
        batch.alter_column("prompt_id", existing_type=sa.Integer, nullable=False)
        batch.create_foreign_key("fk_agent_prompt", "prompt", ["prompt_id"], ["id"], ondelete="RESTRICT")
        batch.create_index("ix_agent_prompt_id", ["prompt_id"])
        batch.drop_column("master_prompt")


def downgrade() -> None:
    with op.batch_alter_table("agent") as batch:
        batch.add_column(sa.Column("master_prompt", sa.String(20000), nullable=False, server_default=""))
    op.execute("UPDATE agent SET master_prompt = (SELECT prompt.body FROM prompt WHERE prompt.id = agent.prompt_id)")
    with op.batch_alter_table("agent") as batch:
        batch.drop_index("ix_agent_prompt_id")
        batch.drop_constraint("fk_agent_prompt", type_="foreignkey")
        batch.drop_column("prompt_id")
    op.drop_table("prompt")
