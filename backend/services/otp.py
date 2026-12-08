"""Exhibitor sign-in codes: hashed, single-use, time-limited, rate-limited per email.

Every request gets a row, whether or not the email is on the allowlist, so listed and
unlisted emails follow the same database path and share the same per-email limit
(research R4). Only the route decides whether to send the code.
"""

import hashlib
import hmac
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from core.config import Settings
from db.models import Otp

CODE_VALIDITY = timedelta(minutes=5)
MAX_ATTEMPTS = 5
EMAIL_WINDOW = timedelta(minutes=10)
MAX_PER_EMAIL = 3


class InvalidCode(Exception):
    """Unknown id, consumed, expired, locked, wrong code, or email no longer allowlisted."""


class TooManyRequests(Exception):
    """The email already has MAX_PER_EMAIL requests inside EMAIL_WINDOW."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class OtpService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._sessions = session_factory
        self._settings = settings
        self._clock = clock

    def _now(self) -> datetime:
        # SQLite stores no offset, so rows hold naive UTC; compare like with like.
        return self._clock().astimezone(UTC).replace(tzinfo=None)

    def _hash(self, code: str) -> str:
        key = self._settings.jwt_secret.get_secret_value().encode()
        return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()

    def issue(self, email: str) -> tuple[str, str]:
        """Store a new code for `email` and return (id, code). Raises TooManyRequests."""
        now = self._now()
        window_start = now - EMAIL_WINDOW
        with self._sessions.begin() as session:
            # Purge rows past the window; rows that are expired but recent still count.
            session.execute(delete(Otp).where(Otp.created_at < window_start))
            recent = session.scalar(
                select(func.count())
                .select_from(Otp)
                .where(Otp.email == email, Otp.created_at >= window_start)
            )
            if recent >= MAX_PER_EMAIL:
                raise TooManyRequests
            code = f"{secrets.randbelow(1_000_000):06d}"
            otp_id = uuid.uuid4().hex
            session.add(
                Otp(
                    id=otp_id,
                    email=email,
                    otp_hash=self._hash(code),
                    created_at=now,
                    expires_at=now + CODE_VALIDITY,
                    attempts=0,
                )
            )
        return otp_id, code

    def verify(self, otp_id: str, code: str) -> str:
        """Consume the code and return its email. Raises InvalidCode for every failure."""
        now = self._now()
        with self._sessions.begin() as session:
            row = session.get(Otp, otp_id)
            if row is None:
                raise InvalidCode
            email, matches = row.email, hmac.compare_digest(row.otp_hash, self._hash(code))
            # The read above is not a lock, so the limits are re-checked inside one
            # conditional UPDATE: concurrent guesses can neither lose an attempt nor
            # consume the same code twice.
            usable = (
                Otp.id == otp_id,
                Otp.consumed_at.is_(None),
                Otp.attempts < MAX_ATTEMPTS,
                Otp.expires_at >= now,
            )
            change = {"consumed_at": now} if matches else {"attempts": Otp.attempts + 1}
            updated = session.execute(update(Otp).where(*usable).values(**change)).rowcount
        if not matches or updated != 1:
            raise InvalidCode
        # A row for an unlisted email (or one removed since) can never produce a token.
        if email not in self._settings.exhibitor_emails:
            raise InvalidCode
        return email
