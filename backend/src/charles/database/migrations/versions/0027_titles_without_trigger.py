"""A run's title is its agent's name: older runs and their sessions lose the `` (scheduled)`` or `` (manual)`` suffix.

Only that exact ending is cut, so a title like ``Fix (manual) login`` stays as it is. The downgrade leaves titles
alone: which suffix each row had is not kept.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

SUFFIXES = (" (scheduled)", " (manual)")


def upgrade() -> None:
    for table in ("task", "agent_session"):
        for suffix in SUFFIXES:
            # GLOB is case-sensitive and has no `_` wildcard, unlike LIKE.
            op.execute(
                f"UPDATE {table} SET title = substr(title, 1, length(title) - {len(suffix)})"
                f" WHERE title GLOB '*{suffix}'"
            )


def downgrade() -> None:
    pass
