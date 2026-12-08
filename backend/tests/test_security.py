import base64
import json
from datetime import timedelta

import jwt
import pytest


def _settings():
    from core.config import get_settings

    return get_settings()


def test_token_claims(settings_env):
    from core.security import create_access_token

    token = create_access_token("exhibitor@example.com", _settings())
    claims = jwt.decode(token, _settings().jwt_secret.get_secret_value(), algorithms=["HS256"])
    assert claims["sub"] == "exhibitor@example.com"
    assert claims["exp"] - claims["iat"] == 43200


def test_verify_roundtrip(settings_env):
    from core.security import create_access_token, verify_access_token

    token = create_access_token("exhibitor@example.com", _settings())
    assert verify_access_token(token, _settings()) == "exhibitor@example.com"


def _tamper(token: str) -> str:
    header, payload, signature = token.split(".")
    data = json.loads(base64.urlsafe_b64decode(payload + "=="))
    data["sub"] = "attacker@example.com"
    forged = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    return f"{header}.{forged}.{signature}"


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda mk: mk("exhibitor@example.com", secret="w" * 64), id="wrong-secret"),
        pytest.param(
            lambda mk: mk("exhibitor@example.com", exp_delta=timedelta(seconds=-1)), id="expired"
        ),
        pytest.param(lambda mk: _tamper(mk("exhibitor@example.com")), id="tampered"),
        pytest.param(
            lambda mk: jwt.encode({"sub": "exhibitor@example.com"}, None, algorithm="none"),
            id="alg-none",
        ),
        pytest.param(lambda mk: "not-a-token", id="garbage"),
    ],
)
def test_invalid_tokens_raise_auth_error(settings_env, make_token, build):
    from core.security import AuthError, verify_access_token

    with pytest.raises(AuthError):
        verify_access_token(build(make_token), _settings())


@pytest.mark.parametrize("missing", ["exp", "iat", "sub"])
def test_missing_claim_raises_auth_error(settings_env, missing):
    import time

    from core.security import AuthError, verify_access_token

    now = int(time.time())
    claims = {"sub": "exhibitor@example.com", "iat": now, "exp": now + 60}
    del claims[missing]
    token = jwt.encode(claims, _settings().jwt_secret.get_secret_value(), algorithm="HS256")
    with pytest.raises(AuthError):
        verify_access_token(token, _settings())


def test_sub_removed_from_allowlist_is_rejected(settings_env, make_token, monkeypatch):
    from core.config import get_settings
    from core.security import AuthError, verify_access_token

    token = make_token("exhibitor@example.com")
    monkeypatch.setenv("EXHIBITOR_EMAILS", "someone-else@example.com")
    get_settings.cache_clear()
    with pytest.raises(AuthError):
        verify_access_token(token, get_settings())
