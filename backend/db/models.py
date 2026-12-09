"""ORM models. Each table also has a hand-written Alembic revision in db/migrations/versions."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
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
