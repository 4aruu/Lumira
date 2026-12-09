import re

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

LISTED = "exhibitor@example.com"
UNLISTED = "stranger@example.com"
GENERIC = {
    "success": True,
    "message": "If this email is registered, a code was sent.",
}


class FakeEmail:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[str, str]] = []
        self.fail = fail

    def send_otp(self, receiver_email: str, otp: str) -> bool:
        if self.fail:
            raise RuntimeError("smtp down")
        self.sent.append((receiver_email, otp))
        return True


@pytest.fixture
def db(settings_env):
    from db.base import Base
    from db.engine import get_engine
    from db.models import Otp  # noqa: F401

    Base.metadata.create_all(get_engine())
    return get_engine()


@pytest.fixture
def fake_email(app):
    from routes.auth_routes import get_email_service

    fake = FakeEmail()
    app.dependency_overrides[get_email_service] = lambda: fake
    return fake


def _otp_count(engine) -> int:
    from db.models import Otp

    with sessionmaker(bind=engine)() as session:
        return session.scalar(select(func.count()).select_from(Otp))


def _generate(client, email):
    return client.post("/api/auth/otp/generate", json={"email": email})


def test_generate_listed_sends_once_with_generic_body(client, db, fake_email):
    response = _generate(client, " Exhibitor@Example.com ")
    assert response.status_code == 200
    body = response.json()
    assert {k: body[k] for k in GENERIC} == GENERIC
    assert re.fullmatch(r"[0-9a-f]{32}", body["session_id"])
    assert len(fake_email.sent) == 1
    assert fake_email.sent[0][0] == LISTED


def test_generate_unlisted_same_body_and_no_send(client, db, fake_email):
    response = _generate(client, UNLISTED)
    assert response.status_code == 200
    assert set(response.json()) == set(GENERIC) | {"session_id"}
    assert {k: response.json()[k] for k in GENERIC} == GENERIC
    assert fake_email.sent == []


@pytest.mark.parametrize("email", [LISTED, UNLISTED])
def test_generate_writes_exactly_one_row(client, db, fake_email, email):
    _generate(client, email)
    assert _otp_count(db) == 1


def test_send_happens_outside_the_response(app, db):
    from routes.auth_routes import get_email_service

    app.dependency_overrides[get_email_service] = lambda: FakeEmail(fail=True)
    response = _generate(TestClient(app, raise_server_exceptions=False), LISTED)
    assert response.status_code == 200
    assert {k: response.json()[k] for k in GENERIC} == GENERIC


def test_verify_right_code_returns_token(client, db, fake_email):
    from core.config import get_settings

    session_id = _generate(client, LISTED).json()["session_id"]
    code = fake_email.sent[0][1]
    response = client.post("/api/auth/otp/verify", json={"session_id": session_id, "otp": code})
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["email"] == LISTED
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 43200
    claims = jwt.decode(
        body["access_token"], get_settings().jwt_secret.get_secret_value(), algorithms=["HS256"]
    )
    assert claims["sub"] == LISTED


def test_verify_unlisted_row_is_refused(client, db, fake_email):
    from core.config import get_settings
    from services.otp import OtpService

    otp_id, code = OtpService(sessionmaker(bind=db), get_settings()).issue(UNLISTED)
    response = client.post("/api/auth/otp/verify", json={"session_id": otp_id, "otp": code})
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired code"}


def test_verify_wrong_code_is_refused(client, db, fake_email):
    session_id = _generate(client, LISTED).json()["session_id"]
    code = fake_email.sent[0][1]
    wrong = "000000" if code != "000000" else "111111"
    response = client.post("/api/auth/otp/verify", json={"session_id": session_id, "otp": wrong})
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired code"}


def test_fourth_generate_is_429(client, db, fake_email):
    for _ in range(3):
        assert _generate(client, UNLISTED).status_code == 200
    assert _generate(client, UNLISTED).status_code == 429


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b", "a b@c.com", "x" * 250 + "@ex.com"])
def test_generate_rejects_malformed_email(client, db, fake_email, email):
    assert _generate(client, email).status_code == 422


@pytest.mark.parametrize(
    ("session_id", "otp"),
    [
        ("z" * 32, "123456"),
        ("a" * 31, "123456"),
        ("a" * 32, "12345"),
        ("a" * 32, "1234567"),
        ("a" * 32, "12a456"),
    ],
)
def test_verify_rejects_malformed_fields(client, db, fake_email, session_id, otp):
    response = client.post("/api/auth/otp/verify", json={"session_id": session_id, "otp": otp})
    assert response.status_code == 422
