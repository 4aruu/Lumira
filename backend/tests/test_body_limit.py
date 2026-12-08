"""US5: oversized request bodies are refused before the handler parses them."""

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

MB = 1024 * 1024


@pytest.fixture
def app_and_calls():
    from core.bodylimit import BodyLimitMiddleware

    calls: list[str] = []
    inner = FastAPI()

    for path in ("/api/upload", "/api/convert", "/api/stt", "/api/chat"):

        @inner.post(path)
        async def handler(request: Request, _path: str = path):
            calls.append(_path)
            return {"size": len(await request.body())}

    inner.add_middleware(BodyLimitMiddleware, max_upload_mb=1)
    return TestClient(inner), calls


def _chunks(total: int, size: int = 64 * 1024):
    sent = 0
    while sent < total:
        part = min(size, total - sent)
        sent += part
        yield b"x" * part


@pytest.mark.parametrize(
    ("path", "limit"),
    [
        ("/api/upload", 2 * MB),  # MAX_UPLOAD_MB (1 here) + 1 MB
        ("/api/convert", 2 * MB),
        ("/api/stt", 11 * MB),
        ("/api/chat", 1 * MB),
    ],
)
def test_content_length_over_limit_is_413_before_handler(app_and_calls, path, limit):
    client, calls = app_and_calls
    response = client.post(path, content=b"x" * (limit + 1))
    assert response.status_code == 413
    assert response.json() == {"detail": "Request too large"}
    assert calls == []


@pytest.mark.parametrize(("path", "limit"), [("/api/upload", 2 * MB), ("/api/chat", 1 * MB)])
def test_at_limit_passes(app_and_calls, path, limit):
    client, calls = app_and_calls
    response = client.post(path, content=b"x" * limit)
    assert response.status_code == 200
    assert response.json() == {"size": limit}


def test_chunked_body_over_limit_is_413(app_and_calls):
    client, _calls = app_and_calls
    response = client.post("/api/chat", content=_chunks(MB + 1))
    assert response.status_code == 413
    assert response.json() == {"detail": "Request too large"}


def test_chunked_body_within_limit_passes(app_and_calls):
    client, _calls = app_and_calls
    response = client.post("/api/chat", content=_chunks(MB))
    assert response.status_code == 200


def test_real_app_uses_settings_upload_limit(settings_env, monkeypatch, restore_root_logger):
    from core.config import get_settings
    from main import create_app

    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    client = TestClient(create_app(get_settings()))
    response = client.post("/api/upload", content=b"x" * (2 * MB + 1))
    assert response.status_code == 413
    assert "x-request-id" in {k.lower() for k in response.headers}
