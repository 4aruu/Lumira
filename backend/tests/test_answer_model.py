"""The answer model is loaded at startup and stays loaded, so the first question is quick."""

import socket

import pytest

from tests.fake_ollama import fake_ollama


@pytest.fixture
def dead_ollama(monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{port}")


def _use(monkeypatch, server) -> None:
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.port}")


def test_loading_asks_ollama_to_keep_the_model_loaded_all_day(monkeypatch):
    from services import answer_model

    with fake_ollama(["llama3.2:latest"]) as server:
        _use(monkeypatch, server)
        answer_model.load_answer_model()
    assert [(r["model"], r["keep_alive"]) for r in server.generate_requests] == [
        ("llama3.2", "24h")
    ]


def test_loading_survives_ollama_being_off(dead_ollama, caplog):
    from services import answer_model

    answer_model.load_answer_model()  # must not stop the rest of Lumira from starting
    assert "answer model failed to load" in caplog.text


def test_check_passes_when_model_is_installed(monkeypatch):
    from services import answer_model

    with fake_ollama(["llama3.2:latest", "other:1b"]) as server:
        _use(monkeypatch, server)
        answer_model.answer_model_check()


def test_check_fails_when_model_is_missing(monkeypatch):
    from services import answer_model

    with fake_ollama(["llama3.2-vision:latest"]) as server:
        _use(monkeypatch, server)
        with pytest.raises(RuntimeError, match="llama3.2"):
            answer_model.answer_model_check()


def test_check_fails_when_ollama_is_off(dead_ollama):
    from services import answer_model

    with pytest.raises(ConnectionError):
        answer_model.answer_model_check()


def test_visitor_questions_use_the_same_model_and_keep_alive():
    import bot
    from services import answer_model

    assert bot.model.model == answer_model.MODEL
    assert bot.model.keep_alive == answer_model.KEEP_ALIVE


def test_startup_loads_the_answer_model(app, monkeypatch):
    from fastapi.testclient import TestClient

    import main

    loaded = []
    monkeypatch.setattr(main.answer_model, "load_answer_model", lambda: loaded.append(True))
    with TestClient(app):
        assert loaded == [True]


def test_ready_reports_the_answer_model(client, dead_ollama):
    checks = client.get("/api/ready").json()["checks"]
    assert checks["answer_model"] == {"ok": False, "error": "ConnectionError"}


def test_transcription_check_fails_until_whisper_is_loaded(monkeypatch):
    from services import stt_service

    monkeypatch.setattr(stt_service, "stt_model", None)
    with pytest.raises(RuntimeError, match="not loaded"):
        stt_service.transcription_check()
    monkeypatch.setattr(stt_service, "stt_model", object())
    stt_service.transcription_check()


def test_ready_leaves_transcription_out_when_it_is_switched_off(client):
    # settings_env sets STT_ENABLED=false
    assert "transcription" not in client.get("/api/ready").json()["checks"]
