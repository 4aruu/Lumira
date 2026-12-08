"""FR-016: sign-in codes and secrets never reach the logs, even when sending fails loudly."""

import logging
import re
from secrets import token_urlsafe

import pytest

LISTED = "exhibitor@example.com"


class LeakySmtp:
    """Stands in for smtplib.SMTP_SSL and fails with an error that quotes the whole email."""

    sent: list[str] = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        pass

    def send_message(self, msg):
        text = msg.as_string()
        LeakySmtp.sent.append(text)
        raise RuntimeError(f"SMTP refused message: {text}")


@pytest.fixture
def db(settings_env):
    from db.base import Base
    from db.engine import get_engine
    from db.models import Otp  # noqa: F401

    Base.metadata.create_all(get_engine())


def test_send_failure_logs_no_code_or_secret(client, db, monkeypatch, caplog, capsys):
    from core.config import get_settings
    from services import email as email_module

    # Random per run (never hard-coded), so a match can only be a real leak.
    monkeypatch.setenv("SMTP_PASSWORD", token_urlsafe(12))
    monkeypatch.setenv("JWT_SECRET", token_urlsafe(48))
    get_settings.cache_clear()
    LeakySmtp.sent = []
    monkeypatch.setattr(email_module.smtplib, "SMTP_SSL", LeakySmtp)
    caplog.set_level(logging.DEBUG)

    response = client.post("/api/auth/otp/generate", json={"email": LISTED})
    assert response.status_code == 200
    assert len(LeakySmtp.sent) == 1  # the real EmailService ran and failed

    code = re.search(r"\b(\d{6})\b", LeakySmtp.sent[0]).group(1)
    settings = get_settings()
    secrets = {
        "code": code,
        "smtp password": settings.smtp_password.get_secret_value(),
        "jwt secret": settings.jwt_secret.get_secret_value(),
    }
    log_files = "".join(
        path.read_text("utf-8", errors="replace") for path in settings.log_dir.glob("*.log*")
    )
    captured = capsys.readouterr()
    outputs = {
        "records": caplog.text,
        "stdout": captured.out,
        "stderr": captured.err,
        "files": log_files,
    }

    assert "sign-in code email failed" in caplog.text  # the failure itself is logged
    for secret_name, value in secrets.items():
        for output_name, text in outputs.items():
            assert value not in text, f"{secret_name} leaked into {output_name}"
