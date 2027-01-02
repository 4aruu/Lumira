"""ORM models. Each table also has a hand-written Alembic revision in db/migrations/versions."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy import (
    text as sql_text,
)
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Otp(Base):
    """One exhibitor sign-in code request (data-model.md, table `otps`).

    Times are stored as naive UTC: SQLite keeps no offset, so services/otp.py writes and
    compares UTC values without tzinfo.
    """

    __tablename__ = "otps"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    otp_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Document(Base):
    """One indexed version of one project PDF (specs/004-rag-agent/data-model.md, `documents`).

    status: building -> active -> replaced, or building -> failed. At most one active per project.
    """

    __tablename__ = "documents"
    __table_args__ = (
        Index(
            "ux_documents_active",
            "project",
            unique=True,
            sqlite_where=sql_text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(255), index=True)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(255))
    page_count: Mapped[int] = mapped_column(Integer)
    char_count: Mapped[int] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Passage(Base):
    """A section of a project PDF with a page for every line (data-model.md, `passages`)."""

    __tablename__ = "passages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    project: Mapped[str] = mapped_column(String(255))
    ord: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(255))
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    lines: Mapped[list] = mapped_column(JSON)  # [[page, text], ...]
    context_header: Mapped[str] = mapped_column(String(512))
    embedding: Mapped[bytes] = mapped_column(LargeBinary)  # float32[384]
