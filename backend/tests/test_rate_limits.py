import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

CONTRACT_429 = {"detail": "Too many requests. Please wait a moment and try again."}


# --- T033: proof that slowapi applies two stacked limits with different keys ---


def _proof_app():
    from slowapi import Limiter, _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    def by_ip(request: Request) -> str:
        return request.client.host

    def by_session(request: Request) -> str:
        return "s:" + request.headers.get("X-Session-ID", "")

    limiter = Limiter(key_func=by_ip, key_style="endpoint", storage_uri="memory://")
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # The innermost decorator is checked first, and slowapi stops at the first refusal:
    # session innermost means a session-refused request never charges the IP bucket.
    @app.get("/x")
    @limiter.limit("5/minute")
    @limiter.limit("2/minute", key_func=by_session)
    def x(request: Request):
        return {"ok": True}

    return app


def test_stacked_limits_each_trip_independently():
    client = TestClient(_proof_app())
    a = {"X-Session-ID": "a"}
    assert [client.get("/x", headers=a).status_code for _ in range(3)] == [200, 200, 429]
    assert client.get("/x", headers={"X-Session-ID": "b"}).status_code == 200  # same IP
    codes = [client.get("/x", headers={"X-Session-ID": f"n{i}"}).status_code for i in range(3)]
    # a, a and b charged the IP bucket (3 of 5); the session-refused third "a" did not.
    # n0 and n1 are the 4th and 5th, n2 trips the IP limit.
    assert codes == [200, 200, 429]


# --- T034: the real app ---


@pytest.fixture
def chat_stub(monkeypatch):
    import analytics
    from routes import chat as chat_module

    monkeypatch.setattr(chat_module, "ask_lumira", lambda *a, **k: iter(["ok"]))
    monkeypatch.setattr(chat_module, "_dataset_exists", lambda f: True)
    monkeypatch.setattr(chat_module, "_is_qr_active", lambda f: True)
    monkeypatch.setattr(analytics, "log_message", lambda *a, **k: None)


def _limits(monkeypatch, **values):
    from core.config import get_settings

    for name, value in values.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()


def _chat(client, session=None):
    headers = {"X-Session-ID": session} if session else {}
    return client.post("/api/chat", json={"message": "hi", "active_file": "P.pdf"}, headers=headers)


def test_eleventh_chat_from_one_session_is_429(client, chat_stub):
    codes = [_chat(client, "s_1_aaaaaa").status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]
    response = _chat(client, "s_1_aaaaaa")
    assert response.json() == CONTRACT_429
    assert int(response.headers["Retry-After"]) > 0
    assert _chat(client, "s_2_bbbbbb").status_code == 200  # another visitor, same IP


def test_without_session_header_only_ip_limit_applies(client, chat_stub, monkeypatch):
    _limits(monkeypatch, RATE_LIMIT_CHAT_SESSION="1/minute", RATE_LIMIT_CHAT_IP="3/minute")
    assert [_chat(client).status_code for _ in range(4)] == [200, 200, 200, 429]


def test_malformed_session_header_falls_back_to_ip_limit(client, chat_stub, monkeypatch):
    _limits(monkeypatch, RATE_LIMIT_CHAT_SESSION="1/minute", RATE_LIMIT_CHAT_IP="3/minute")
    codes = [_chat(client, "bad id!").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_flooding_session_does_not_use_up_the_ip_bucket(client, chat_stub, monkeypatch):
    # SC-006: one session's refused flood must not lock out other visitors on the same IP.
    _limits(monkeypatch, RATE_LIMIT_CHAT_SESSION="2/minute", RATE_LIMIT_CHAT_IP="5/minute")
    flood = [_chat(client, "s_1_flood").status_code for _ in range(20)]
    assert flood == [200, 200] + [429] * 18
    others = [_chat(client, f"s_{i}_other").status_code for i in range(2, 5)]
    assert others == [200, 200, 200]


@pytest.mark.parametrize(
    ("env", "method", "path", "kwargs"),
    [
        ("RATE_LIMIT_SPEAK", "GET", "/api/speak", {"params": {"text": "hi"}}),
        ("RATE_LIMIT_STT", "POST", "/api/stt", {"files": {"file": ("a.webm", b"x")}}),
        (
            "RATE_LIMIT_VISIT",
            "POST",
            "/api/analytics/session/start",
            {"json": {"session_id": "s_1_aaaaaa", "project": "P.pdf"}},
        ),
    ],
)
def test_session_refusals_do_not_charge_ip_on_other_routes(
    client, monkeypatch, env, method, path, kwargs
):
    import analytics
    from routes import chat as chat_module

    async def fake_speak(text, voice=None):
        return {"ok": True}

    monkeypatch.setattr(chat_module, "tts_speak", fake_speak)
    monkeypatch.setattr(analytics, "start_session", lambda *a, **k: None)
    _limits(monkeypatch, **{f"{env}_SESSION": "1/minute", f"{env}_IP": "3/minute"})
    for _ in range(5):
        client.request(method, path, headers={"X-Session-ID": "s_9_flood"}, **kwargs)
    other = client.request(method, path, headers={"X-Session-ID": "s_9_other"}, **kwargs)
    assert other.status_code != 429


def test_many_sessions_trip_the_ip_limit(client, chat_stub, monkeypatch):
    _limits(monkeypatch, RATE_LIMIT_CHAT_IP="3/minute")
    codes = [_chat(client, f"s_{i}_xxxxxx").status_code for i in range(4)]
    assert codes == [200, 200, 200, 429]


def test_forwarded_for_only_trusted_from_localhost(settings_env):
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    from core.ratelimit import ip_key

    inner = FastAPI()

    @inner.get("/ip")
    def ip(request: Request):
        return {"key": ip_key(request)}

    app = ProxyHeadersMiddleware(inner, trusted_hosts="127.0.0.1")
    spoof = {"X-Forwarded-For": "6.6.6.6"}
    untrusted = TestClient(app, client=("203.0.113.9", 1234))
    assert untrusted.get("/ip", headers=spoof).json() == {"key": "203.0.113.9"}
    tunnel = TestClient(app, client=("127.0.0.1", 1234))
    assert tunnel.get("/ip", headers=spoof).json() == {"key": "6.6.6.6"}


def test_otp_generate_limited_per_ip(client, monkeypatch):
    from routes.auth_routes import get_email_service

    _limits(monkeypatch, RATE_LIMIT_OTP_GENERATE_IP="2/minute")
    from db.base import Base
    from db.engine import get_engine
    from db.models import Otp  # noqa: F401

    Base.metadata.create_all(get_engine())
    client.app.dependency_overrides[get_email_service] = lambda: type(
        "E", (), {"send_otp": lambda self, e, c: True}
    )()
    codes = [
        client.post("/api/auth/otp/generate", json={"email": f"u{i}@example.com"}).status_code
        for i in range(3)
    ]
    assert codes == [200, 200, 429]


def test_otp_verify_limited_per_ip(client, monkeypatch):
    _limits(monkeypatch, RATE_LIMIT_OTP_VERIFY_IP="2/minute")
    from db.base import Base
    from db.engine import get_engine
    from db.models import Otp  # noqa: F401

    Base.metadata.create_all(get_engine())
    body = {"session_id": "a" * 32, "otp": "123456"}
    codes = [client.post("/api/auth/otp/verify", json=body).status_code for _ in range(3)]
    assert codes == [401, 401, 429]


def test_exists_limited_per_endpoint_not_per_url(client, monkeypatch):
    _limits(monkeypatch, RATE_LIMIT_EXISTS_IP="2/minute")
    codes = [client.get(f"/api/files/p{i}.pdf/exists").status_code for i in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.parametrize(
    ("env", "method", "path", "kwargs"),
    [
        ("RATE_LIMIT_SPEAK_SESSION", "GET", "/api/speak", {"params": {"text": "hi"}}),
        ("RATE_LIMIT_STT_SESSION", "POST", "/api/stt", {"files": {"file": ("a.webm", b"x")}}),
        (
            "RATE_LIMIT_VISIT_SESSION",
            "POST",
            "/api/analytics/session/start",
            {"json": {"session_id": "s_1_aaaaaa", "project": "P.pdf"}},
        ),
    ],
)
def test_other_public_routes_limited_per_session(client, monkeypatch, env, method, path, kwargs):
    import analytics
    from routes import chat as chat_module

    async def fake_speak(text, voice=None):
        return {"ok": True}

    monkeypatch.setattr(chat_module, "tts_speak", fake_speak)
    monkeypatch.setattr(analytics, "start_session", lambda *a, **k: None)
    _limits(monkeypatch, **{env: "1/minute"})
    headers = {"X-Session-ID": "s_9_zzzzzz"}
    first = client.request(method, path, headers=headers, **kwargs)
    second = client.request(method, path, headers=headers, **kwargs)
    assert first.status_code != 429
    assert second.status_code == 429
