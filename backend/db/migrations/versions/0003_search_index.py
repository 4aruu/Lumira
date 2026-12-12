"""Lumira's own search index: documents, passages and their keyword index (FTS5).

Replaces Chroma (specs/004-rag-agent, research R1 and data-model.md).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# External-content FTS5 over passages, kept in sync by triggers. Porter stemming lets
# "gunshot" find "gunshots".
_FTS = [
    """CREATE VIRTUAL TABLE passages_fts USING fts5(
        context_header, text, content='passages', content_rowid='id',
        tokenize='porter unicode61'
    )""",
    """CREATE TRIGGER passages_ai AFTER INSERT ON passages BEGIN
        INSERT INTO passages_fts(rowid, context_header, text)
        VALUES (new.id, new.context_header, new.text);
    END""",
    """CREATE TRIGGER passages_ad AFTER DELETE ON passages BEGIN
        INSERT INTO passages_fts(passages_fts, rowid, context_header, text)
        VALUES ('delete', old.id, old.context_header, old.text);
    END""",
    """CREATE TRIGGER passages_au AFTER UPDATE ON passages BEGIN
        INSERT INTO passages_fts(passages_fts, rowid, context_header, text)
        VALUES ('delete', old.id, old.context_header, old.text);
        INSERT INTO passages_fts(rowid, context_header, text)
        VALUES (new.id, new.context_header, new.text);
    END""",
]


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("project", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_documents_project", "documents", ["project"])
    op.create_index(
        "ux_documents_active",
        "documents",
        ["project"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "passages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("project", sa.String(length=255), nullable=False),
        sa.Column("ord", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(length=255), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("context_header", sa.String(length=512), nullable=False),
        sa.Column("embedding", sa.LargeBinary(), nullable=False),
    )
    op.create_index("ix_passages_document_id", "passages", ["document_id"])
    for statement in _FTS:
        op.execute(statement)


def downgrade() -> None:
    for trigger in ("passages_au", "passages_ad", "passages_ai"):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger}")
    op.execute("DROP TABLE IF EXISTS passages_fts")
    op.drop_index("ix_passages_document_id", table_name="passages")
    op.drop_table("passages")
    op.drop_index("ux_documents_active", table_name="documents")
    op.drop_index("ix_documents_project", table_name="documents")
    op.drop_table("documents")
