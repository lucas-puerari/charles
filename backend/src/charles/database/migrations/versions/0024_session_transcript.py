"""Sessions keep their conversation: the transcript as their CLI wrote it, compressed, in chunks.

``session_transcript``: one row per archived session, how far the archive reaches (``version``: a byte offset of the
source, or opencode's last update in ms) and its size before and after compression. ``session_transcript_chunk``: the
bytes of the source from ``start_offset`` to ``end_offset``, zstd-compressed. Filled by the ingest from now on and,
for the transcripts still on disk, by a backfill.

Revision ID: 0024
Revises: 0023
"""

from alembic import op
import sqlalchemy as sa

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "session_transcript",
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("agent_session.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("raw_bytes", sa.Integer(), nullable=False),
        sa.Column("stored_bytes", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "session_transcript_chunk",
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("agent_session.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("start_offset", sa.Integer(), primary_key=True),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("raw_bytes", sa.Integer(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("session_transcript_chunk")
    op.drop_table("session_transcript")
