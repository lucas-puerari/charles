"""A review run can say it found nothing to report: ``task.clean_sha``, the head commit it reviewed and found clean.

Set by the agent (``charles review-clean``) while its run is at work; the inbox offers Approve on the merge request
while its head is still that commit.

Revision ID: 0025
Revises: 0024
"""

from alembic import op
import sqlalchemy as sa

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("task") as batch:
        batch.add_column(sa.Column("clean_sha", sa.String(40)))


def downgrade() -> None:
    with op.batch_alter_table("task") as batch:
        batch.drop_column("clean_sha")
