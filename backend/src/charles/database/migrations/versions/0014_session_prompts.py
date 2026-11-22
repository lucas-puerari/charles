"""Prompts can start sessions from inbox items.

``use_for`` names the item kind, and the built-in instructions become editable prompts.

Revision ID: 0014
Revises: 0013
"""

from datetime import UTC
from datetime import datetime

from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

# The instructions a session from an inbox item started with, until now written in the frontend.
# ``{{url}}``, ``{{title}}``, ``{{ref}}``, ``{{page}}``, ``{{project}}`` are filled from the item.
SEED = [
    (
        "review_requested",
        "Review a merge request",
        'Review the merge request {{url}} ("{{title}}") and report your findings.',
    ),
    (
        "checks_failed",
        "Fix failing checks",
        'The checks of merge request {{url}} ("{{title}}") are failing. Find the cause and fix it.',
    ),
    (
        "changes_requested",
        "Address review threads",
        'Address the open review threads of merge request {{url}} ("{{title}}").',
    ),
    (
        "merge_conflict",
        "Resolve merge conflicts",
        'Resolve the merge conflicts of merge request {{url}} ("{{title}}").',
    ),
    (
        "ready_to_merge",
        "Merge an approved merge request",
        'Merge request {{url}} ("{{title}}") is approved with green checks. Merge it.',
    ),
    ("issue_assigned", "Work on an issue", "Work on issue {{url}}: {{title}}."),
    ("notion_task", "Work on a task", "{{title}}\n\nNotion task: {{url}}"),
    (
        "gitlab_mention",
        "Answer a GitLab mention",
        'Answer the comment that mentions you at {{url}}: "{{title}}".',
    ),
    (
        "notion_comment",
        "Answer a Notion comment",
        'Answer the open comment thread on the Notion page "{{page}}": {{url}}',
    ),
]


def upgrade() -> None:
    with op.batch_alter_table("prompt") as batch:
        batch.add_column(sa.Column("use_for", sa.String(32), nullable=True))
        batch.create_unique_constraint("uq_prompt_use_for", ["use_for"])
    prompt = sa.table(
        "prompt",
        sa.column("name", sa.String),
        sa.column("body", sa.String),
        sa.column("use_for", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    taken = {row[0] for row in op.get_bind().execute(sa.text("SELECT name FROM prompt"))}
    now = datetime.now(UTC)
    rows = [
        {"name": name, "body": body, "use_for": kind, "created_at": now, "updated_at": now}
        for kind, name, body in SEED
        if name not in taken
    ]
    if rows:
        op.bulk_insert(prompt, rows)


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM prompt WHERE use_for IS NOT NULL AND id NOT IN (SELECT prompt_id FROM agent)"))
    with op.batch_alter_table("prompt") as batch:
        batch.drop_constraint("uq_prompt_use_for", type_="unique")
        batch.drop_column("use_for")
