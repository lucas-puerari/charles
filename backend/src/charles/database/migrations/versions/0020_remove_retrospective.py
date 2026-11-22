"""Remove the retrospective: its setting, agent, prompt, schedules and runs, and agent edits of prompts.

The ``retrospective`` setting names the agent and prompt the retrospective ran. The agent goes with its
schedules and runs; its prompt goes too unless another agent uses it. Prompt revisions lose ``author`` (only
the user edits prompts now) and ``evidence`` (the runs an agent's edit cited).

Downgrade brings the columns back (every revision by the user, no evidence), not the deleted rows.

Revision ID: 0020
Revises: 0019
"""

import json

from alembic import op
import sqlalchemy as sa

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    value = conn.execute(sa.text("SELECT value FROM setting WHERE key = 'retrospective'")).scalar()
    if value is not None:
        ids = json.loads(value) if isinstance(value, str) else value
        agent_id, prompt_id = ids.get("agent_id"), ids.get("prompt_id")
        if agent_id is not None:
            conn.execute(sa.text("DELETE FROM task WHERE agent_id = :id"), {"id": agent_id})
            conn.execute(sa.text("DELETE FROM schedule WHERE agent_id = :id"), {"id": agent_id})
            conn.execute(sa.text("DELETE FROM agent WHERE id = :id"), {"id": agent_id})
        if (
            prompt_id is not None
            and not conn.execute(sa.text("SELECT id FROM agent WHERE prompt_id = :id"), {"id": prompt_id}).first()
        ):
            conn.execute(sa.text("UPDATE task SET prompt_id = NULL WHERE prompt_id = :id"), {"id": prompt_id})
            conn.execute(sa.text("DELETE FROM prompt_revision WHERE prompt_id = :id"), {"id": prompt_id})
            conn.execute(sa.text("DELETE FROM prompt WHERE id = :id"), {"id": prompt_id})
        conn.execute(sa.text("DELETE FROM setting WHERE key = 'retrospective'"))
    with op.batch_alter_table("prompt_revision") as batch:
        batch.drop_column("evidence")
        batch.drop_column("author")


def downgrade() -> None:
    with op.batch_alter_table("prompt_revision") as batch:
        batch.add_column(sa.Column("author", sa.String(100), nullable=False, server_default="user"))
        batch.add_column(sa.Column("evidence", sa.JSON(), nullable=False, server_default="[]"))
