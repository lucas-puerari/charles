"""Proposals beyond GitLab threads, structured options, one active proposal per subject.

- ``thread_url`` becomes ``url`` (optional): a link to show, the GitLab thread or the page a run works on.
- ``kind``: ``gitlab`` (a merge request thread) or ``run`` (a decision a Charles run leaves to the user).
- ``key``: what the proposal is about, canonical; at most one active (not resolved) proposal per key.
- ``project_dir``: where a new session works on the answer when the proposing run is gone.
- ``options``: ``[{"label", "detail"}]`` instead of plain strings.

Revision ID: 0018
Revises: 0017
"""

import json
import re

from alembic import op
import sqlalchemy as sa

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

# Same canonical form as ``charles.proposals.gitlab_key`` (migrations do not import the app).
_THREAD = re.compile(r"^https://(?P<host>[^/\s]+)/(?P<project>[^\s#?]+?)/-/merge_requests/(?P<iid>\d+)(?:[/?#]\S*)?$")
_NOTE = re.compile(r"#note_(\d+)$")


def _key(url: str, row_id: int) -> str:
    match = _THREAD.match(url.strip())
    if match is None:
        return f"legacy:{row_id}"
    note = _NOTE.search(url.strip())
    host, project, iid = match.group("host").lower(), match.group("project").lower(), match.group("iid")
    return f"gitlab:{host}/{project}!{iid}#{note.group(1) if note else ''}"


def upgrade() -> None:
    op.drop_index("ix_proposal_thread_url", "proposal")
    with op.batch_alter_table("proposal") as batch:
        batch.alter_column("thread_url", new_column_name="url", existing_type=sa.String(1000), nullable=True)
        batch.add_column(sa.Column("kind", sa.String(16), nullable=False, server_default="gitlab"))
        batch.add_column(sa.Column("key", sa.String(1100), nullable=False, server_default=""))
        batch.add_column(sa.Column("project_dir", sa.String(1024)))

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, url, options, status FROM proposal ORDER BY created_at DESC, id DESC"))
    seen: set[str] = set()
    for row_id, url, options, status in rows.fetchall():
        key = _key(url or "", row_id)
        parsed = json.loads(options) if isinstance(options, str) else options
        structured = [o if isinstance(o, dict) else {"label": str(o), "detail": None} for o in parsed or []]
        values = {"id": row_id, "key": key, "options": json.dumps(structured), "status": status}
        if status != "resolved" and key in seen:
            values["status"] = "resolved"  # an older duplicate of an active proposal: the newest one stays
        seen.add(key)
        conn.execute(
            sa.text("UPDATE proposal SET key = :key, options = :options, status = :status WHERE id = :id"), values
        )
    op.create_index("ix_proposal_key", "proposal", ["key"])
    op.create_index(
        "ux_proposal_active_key",
        "proposal",
        ["key"],
        unique=True,
        sqlite_where=sa.text("status != 'resolved'"),
    )


def downgrade() -> None:
    conn = op.get_bind()
    for row_id, options in conn.execute(sa.text("SELECT id, options FROM proposal")).fetchall():
        parsed = json.loads(options) if isinstance(options, str) else options
        flat = [
            f"{o['label']}: {o['detail']}"
            if isinstance(o, dict) and o.get("detail")
            else (o["label"] if isinstance(o, dict) else str(o))
            for o in parsed or []
        ]
        conn.execute(sa.text("UPDATE proposal SET options = :o WHERE id = :id"), {"o": json.dumps(flat), "id": row_id})
    conn.execute(sa.text("UPDATE proposal SET url = '' WHERE url IS NULL"))
    op.drop_index("ux_proposal_active_key", "proposal")
    op.drop_index("ix_proposal_key", "proposal")
    with op.batch_alter_table("proposal") as batch:
        batch.drop_column("project_dir")
        batch.drop_column("key")
        batch.drop_column("kind")
        batch.alter_column("url", new_column_name="thread_url", existing_type=sa.String(1000), nullable=False)
    op.create_index("ix_proposal_thread_url", "proposal", ["thread_url"])
