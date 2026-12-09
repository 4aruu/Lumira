import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

LISTED = "exhibitor@example.com"
UNLISTED = "stranger@example.com"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


def _engine(path):
    from db.base import Base
    from db.engine import create_db_engine
    from db.models import Otp  # noqa: F401  (registers the table)

    engine = create_db_engine(path)
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def engine(settings_env, tmp_path):
    engine = _engine(tmp_path / "otp.db")
    yield engine
    engine.dispose()


@pytest.fixture
def service(engine, clock):
    from core.config import get_settings
    from services.otp import OtpService

    return OtpService(sessionmaker(bind=engine), get_settings(), clock=clock)


def _rows(engine):
    from db.models import Otp

    with sessionmaker(bind=engine)() as session:
        return list(session.scalars(select(Otp)))


def test_issue_returns_id_and_six_digit_code_stored_as_hmac(service, engine):
    from core.config import get_settings

    otp_id, code = service.issue(LISTED)
    assert len(otp_id) == 32 and int(otp_id, 16) >= 0
    assert len(code) == 6 and code.isdigit()
    (row,) = _rows(engine)
    assert row.id == otp_id
    assert row.email == LISTED
    assert row.otp_hash != code
    key = get_settings().jwt_secret.get_secret_value().encode()
    assert row.otp_hash == hmac.new(key, code.encode(), hashlib.sha256).hexdigest()
    assert row.attempts == 0 and row.consumed_at is None


def test_verify_returns_email_then_fails_on_reuse(service):
    from services.otp import InvalidCode

    otp_id, code = service.issue(LISTED)
    assert service.verify(otp_id, code) == LISTED
    with pytest.raises(InvalidCode):
        service.verify(otp_id, code)


def test_wrong_code_counts_attempts_and_locks_after_five(service, engine):
    from services.otp import InvalidCode

    otp_id, code = service.issue(LISTED)
    wrong = "000000" if code != "000000" else "111111"
    for expected_attempts in range(1, 6):
        with pytest.raises(InvalidCode):
            service.verify(otp_id, wrong)
        assert _rows(engine)[0].attempts == expected_attempts
    with pytest.raises(InvalidCode):
        service.verify(otp_id, code)  # 6th try, right code, still refused


def test_code_valid_until_five_minutes(service, clock):
    from services.otp import InvalidCode

    otp_id, code = service.issue(LISTED)
    clock.advance(minutes=4, seconds=59)
    assert service.verify(otp_id, code) == LISTED

    otp_id, code = service.issue(LISTED)
    clock.advance(minutes=5, seconds=1)
    with pytest.raises(InvalidCode):
        service.verify(otp_id, code)


@pytest.mark.parametrize("email", [LISTED, UNLISTED])
def test_fourth_issue_within_ten_minutes_is_refused(service, clock, email):
    from services.otp import TooManyRequests

    for _ in range(3):
        service.issue(email)
        clock.advance(minutes=1)
    with pytest.raises(TooManyRequests):
        service.issue(email)
    clock.advance(minutes=8)  # the first request is now older than 10 minutes
    service.issue(email)


def test_purge_deletes_only_rows_older_than_ten_minutes(service, clock, engine):
    old_id, _ = service.issue("old@example.com")
    clock.advance(minutes=6)
    recent_id, _ = service.issue("recent@example.com")  # expired at 11 min, still counted
    clock.advance(minutes=5)
    service.issue(LISTED)  # every issue purges
    ids = {row.id for row in _rows(engine)}
    assert old_id not in ids
    assert recent_id in ids


def test_code_survives_restart(settings_env, tmp_path, clock):
    from core.config import get_settings
    from services.otp import OtpService

    path = tmp_path / "restart.db"
    first = _engine(path)
    otp_id, code = OtpService(sessionmaker(bind=first), get_settings(), clock=clock).issue(LISTED)
    first.dispose()

    second = _engine(path)
    service = OtpService(sessionmaker(bind=second), get_settings(), clock=clock)
    assert service.verify(otp_id, code) == LISTED
    second.dispose()


def test_two_codes_for_one_email_are_independent(service):
    first_id, first_code = service.issue(LISTED)
    second_id, second_code = service.issue(LISTED)
    assert service.verify(second_id, second_code) == LISTED
    assert service.verify(first_id, first_code) == LISTED


def test_unlisted_email_never_gets_a_token_even_with_the_right_code(service):
    from services.otp import InvalidCode

    otp_id, code = service.issue(UNLISTED)
    with pytest.raises(InvalidCode):
        service.verify(otp_id, code)


def test_unknown_id_is_refused(service):
    from services.otp import InvalidCode

    with pytest.raises(InvalidCode):
        service.verify("0" * 32, "123456")


# --- T055 review: verify must be atomic under concurrent requests (FR-003) ---


def _race(service, monkeypatch, otp_id, codes):
    """Run verify for each code at once, with the hash slowed so reads overlap writes."""
    import threading
    import time

    from services.otp import InvalidCode

    real_hash = service._hash

    def slow_hash(code):
        time.sleep(0.05)
        return real_hash(code)

    monkeypatch.setattr(service, "_hash", slow_hash)
    barrier = threading.Barrier(len(codes))
    results: list[str] = []

    def attempt(code):
        barrier.wait()
        try:
            results.append(service.verify(otp_id, code))
        except InvalidCode:
            results.append("invalid")

    threads = [threading.Thread(target=attempt, args=(c,)) for c in codes]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def _wrong(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_concurrent_wrong_guesses_still_lock_after_five(service, engine, monkeypatch):
    otp_id, code = service.issue(LISTED)
    results = _race(service, monkeypatch, otp_id, [_wrong(code)] * 20)
    assert results == ["invalid"] * 20
    (row,) = _rows(engine)
    assert row.attempts == 5  # every counted guess is recorded; none lost
    from services.otp import InvalidCode

    with pytest.raises(InvalidCode):
        service.verify(otp_id, code)  # locked: the right code no longer works


def test_concurrent_right_guesses_sign_in_once(service, monkeypatch):
    otp_id, code = service.issue(LISTED)
    results = _race(service, monkeypatch, otp_id, [code] * 4)
    assert sorted(results) == sorted([LISTED] + ["invalid"] * 3)
